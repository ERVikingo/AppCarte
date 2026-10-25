import fakeredis
import httpx
import pytest
import redis

from app.cache import CacheRedis
from app.cardtrader.client import TTL_CACHE, ClientCardTrader

TOKEN = "TOKEN-FINTO-123"


@pytest.fixture
def server():
    return fakeredis.FakeRedis()


@pytest.fixture
def cache(server):
    return CacheRedis(server)


class RedisRotto:
    """Redis che non risponde mai."""

    def get(self, *_, **__):
        raise redis.ConnectionError("giù")

    set = delete = get


def test_scrivi_e_leggi(cache):
    cache.scrivi("a", {"x": [1, 2, 3], "nome": "Pokémon"}, 60)
    assert cache.leggi("a") == {"x": [1, 2, 3], "nome": "Pokémon"}


def test_valore_mancante_e_none(cache):
    assert cache.leggi("non-esiste") is None


def test_un_valore_vuoto_e_un_valore_valido(cache):
    cache.scrivi("vuoto", {}, 60)
    cache.scrivi("lista", [], 60)
    assert cache.leggi("vuoto") == {}
    assert cache.leggi("lista") == []


def test_scade(cache, server):
    cache.scrivi("a", 1, 60)
    assert 0 < server.ttl("tcg:a") <= 60


def test_valore_illeggibile_viene_ignorato(cache, server):
    server.set("tcg:rotto", b"non e' compresso")
    assert cache.leggi("rotto") is None


def test_redis_giu_non_blocca_l_app():
    cache = CacheRedis(RedisRotto())
    assert cache.leggi("a") is None
    cache.scrivi("a", 1, 60)  # non solleva


def test_blocco_esclusivo_e_rilasciato(cache):
    with cache.blocco("lavoro", 60) as primo:
        assert primo is True
        with cache.blocco("lavoro", 60) as secondo:
            assert secondo is False
    with cache.blocco("lavoro", 60) as di_nuovo:
        assert di_nuovo is True


def test_blocco_con_nomi_diversi_non_si_ostacolano(cache):
    with cache.blocco("a", 60) as a, cache.blocco("b", 60) as b:
        assert (a, b) == (True, True)


def test_blocco_scaduto_e_ripreso_da_altri_non_viene_cancellato(cache, server):
    with cache.blocco("lavoro", 60) as mio:
        assert mio is True
        server.set("tcg:blocco:lavoro", b"di-un-altro")  # il mio è scaduto, un altro l'ha preso
    assert server.get("tcg:blocco:lavoro") == b"di-un-altro"


def test_blocco_con_redis_giu_lascia_proseguire():
    with CacheRedis(RedisRotto()).blocco("lavoro", 60) as ottenuto:
        assert ottenuto is True


# ---- Uso della cache nel client CardTrader ----


def client_con_cache(cache, risposte, chiamate):
    def handler(request):
        chiamate.append(str(request.url))
        return risposte(request)

    http = httpx.Client(transport=httpx.MockTransport(handler))
    return ClientCardTrader(TOKEN, http=http, pausa_minima=0, attendi=lambda _: None, cache=cache)


def test_la_seconda_chiamata_uguale_arriva_dalla_cache(cache):
    chiamate = []
    ct = client_con_cache(cache, lambda r: httpx.Response(200, json=[{"id": 1}]), chiamate)
    assert ct.espansioni() == [{"id": 1}]
    assert ct.espansioni() == [{"id": 1}]
    assert len(chiamate) == 1


def test_parametri_diversi_non_condividono_la_cache(cache):
    chiamate = []
    ct = client_con_cache(cache, lambda r: httpx.Response(200, json=[]), chiamate)
    ct.blueprint(1)
    ct.blueprint(2)
    ct.blueprint(1)
    assert len(chiamate) == 2


def test_risposta_vuota_viene_messa_in_cache(cache):
    chiamate = []
    ct = client_con_cache(cache, lambda r: httpx.Response(200, json={}), chiamate)
    ct.offerte(expansion_id=5)
    ct.offerte(expansion_id=5)
    assert len(chiamate) == 1


def test_gli_errori_non_finiscono_in_cache(cache):
    chiamate = []
    risposte = iter([httpx.Response(404), httpx.Response(200, json=[{"id": 1}])])
    ct = client_con_cache(cache, lambda r: next(risposte), chiamate)
    with pytest.raises(Exception, match="non trovata"):
        ct.blueprint(9)
    assert ct.blueprint(9) == [{"id": 1}]
    assert len(chiamate) == 2


def test_il_token_non_e_nelle_chiavi_della_cache(cache, server):
    ct = client_con_cache(cache, lambda r: httpx.Response(200, json=[]), [])
    ct.espansioni()
    ct.offerte(expansion_id=1)
    chiavi = [k.decode() for k in server.keys("*")]
    assert chiavi
    assert all(TOKEN not in k for k in chiavi)
    assert all(TOKEN.encode() not in server.get(k) for k in chiavi)


def test_senza_cache_ogni_chiamata_va_in_rete():
    chiamate = []
    http = httpx.Client(
        transport=httpx.MockTransport(lambda r: chiamate.append(1) or httpx.Response(200, json=[]))
    )
    ct = ClientCardTrader(TOKEN, http=http, pausa_minima=0, attendi=lambda _: None)
    ct.espansioni()
    ct.espansioni()
    assert len(chiamate) == 2


def test_le_offerte_restano_in_cache_meno_del_catalogo():
    assert TTL_CACHE["/marketplace/products"] < TTL_CACHE["/blueprints/export"]
