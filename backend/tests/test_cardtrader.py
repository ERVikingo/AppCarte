import httpx
import pytest

from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from scripts.scarica_set import riassumi, trova_gioco, trova_set

TOKEN = "TOKEN-FINTO-123"


def crea_client(handler, **kwargs):
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return ClientCardTrader(TOKEN, http=http, pausa_minima=0, attendi=lambda _: None, **kwargs)


def test_giochi_estrae_l_array():
    def handler(request):
        return httpx.Response(200, json={"array": [{"id": 15, "name": "One Piece"}]})

    assert crea_client(handler).giochi() == [{"id": 15, "name": "One Piece"}]


def test_invia_il_token_nell_intestazione():
    visto = {}

    def handler(request):
        visto["auth"] = request.headers["Authorization"]
        return httpx.Response(200, json=[])

    crea_client(handler).espansioni()
    assert visto["auth"] == f"Bearer {TOKEN}"


def test_offerte_parametri():
    visti = []

    def handler(request):
        visti.append(dict(request.url.params))
        return httpx.Response(200, json={})

    ct = crea_client(handler)
    ct.offerte(expansion_id=3332, lingua="it", foil=True)
    ct.offerte(blueprint_id=7)
    assert visti[0] == {"expansion_id": "3332", "language": "it", "foil": "true"}
    assert visti[1] == {"blueprint_id": "7"}


def test_offerte_richiede_uno_solo_tra_set_e_carta():
    ct = crea_client(lambda r: httpx.Response(200, json={}))
    with pytest.raises(ValueError):
        ct.offerte()
    with pytest.raises(ValueError):
        ct.offerte(expansion_id=1, blueprint_id=2)


def test_riprova_dopo_429():
    chiamate = []

    def handler(request):
        chiamate.append(1)
        if len(chiamate) < 3:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json=[{"id": 1}])

    assert crea_client(handler).espansioni() == [{"id": 1}]
    assert len(chiamate) == 3


def test_rinuncia_dopo_troppi_tentativi():
    ct = crea_client(lambda r: httpx.Response(500), max_tentativi=2)
    with pytest.raises(ErroreCardTrader, match="500"):
        ct.espansioni()


def test_token_rifiutato_senza_rivelarlo():
    ct = crea_client(lambda r: httpx.Response(401))
    with pytest.raises(ErroreCardTrader) as errore:
        ct.espansioni()
    assert TOKEN not in str(errore.value)
    assert "CARDTRADER_TOKEN" in str(errore.value)


def test_repr_non_mostra_il_token():
    assert TOKEN not in repr(crea_client(lambda r: httpx.Response(200, json=[])))


def test_errore_di_rete_non_rivela_il_token():
    def handler(request):
        raise httpx.ConnectError("boom", request=request)

    ct = crea_client(handler, max_tentativi=2)
    with pytest.raises(ErroreCardTrader) as errore:
        ct.espansioni()
    assert TOKEN not in str(errore.value)


GIOCHI = [
    {"id": 1, "name": "Magic", "display_name": "Magic: the Gathering"},
    {"id": 15, "name": "One Piece", "display_name": "One Piece"},
]
SET = [
    {"id": 3332, "code": "op01", "name": "OP-01: Romance Dawn"},
    {"id": 3336, "code": "op02", "name": "OP-02: Paramount War"},
    {"id": 3337, "code": "op02p", "name": "OP-02: Paramount War Promos"},
]


def test_trova_gioco():
    assert trova_gioco(GIOCHI, "one piece")["id"] == 15
    with pytest.raises(ErroreCardTrader, match="Pokemon"):
        trova_gioco(GIOCHI, "Pokemon")


def test_trova_set_per_codice_e_per_nome():
    assert trova_set(SET, "OP01")["id"] == 3332
    assert trova_set(SET, "romance")["id"] == 3332
    with pytest.raises(ErroreCardTrader, match="ambiguo"):
        trova_set(SET, "paramount")  # corrisponde a due set


def test_riassumi():
    def offerta(paese, cent, lingua="en", condizione="Near Mint", graded=False, bundle=1):
        return {
            "price": {"cents": cent, "currency": "EUR"},
            "user": {"country_code": paese},
            "graded": graded,
            "bundle_size": bundle,
            "properties_hash": {"onepiece_language": lingua, "condition": condizione},
        }

    blueprint = [{"id": 1}, {"id": 2}]
    tutte = {
        "1": [offerta("IT", 100), offerta("DE", 300, lingua="jp"), offerta("IT", 500, graded=True)],
        "2": [],
    }
    r = riassumi(blueprint, tutte)
    assert r["carte"] == 2
    assert r["carte_con_offerte"] == 1
    assert r["offerte"] == 3
    assert r["paesi_venditori"] == {"IT": 2, "DE": 1}
    assert r["lingue"] == {"en": 2, "jp": 1}
    assert r["gradate"] == 1
    # Solo Near Mint non gradate e non in bundle, di tutti i paesi, divise per lingua
    assert r["prezzi_near_mint_eur_per_lingua"] == {
        "en": {"n": 1, "min": 1.0, "mediana": 1.0, "max": 1.0},
        "jp": {"n": 1, "min": 3.0, "mediana": 3.0, "max": 3.0},
    }


def test_le_categorie_di_pokemon_si_riconoscono():
    from app.importazione.cardtrader import e_carta_singola, tipo_sigillato

    assert e_carta_singola("Pokémon Singles") and e_carta_singola("One Piece Single Card")
    assert not e_carta_singola("Pokémon Sleeves")
    assert tipo_sigillato("Pokémon Singles") is None
    assert tipo_sigillato("Pokémon Booster Box") == "box"
    assert tipo_sigillato("Pokémon Preconstructed Deck") == "mazzo"


def test_la_rarita_si_legge_per_ogni_gioco():
    from app.importazione.cardtrader import _dati_carta

    blueprint = {"name": "Charizard", "fixed_properties": {"pokemon_rarity": "Holo Rare"}}
    assert _dati_carta(blueprint, [])["rarita"] == "Holo Rare"
    offerte = [{"properties_hash": {"onepiece_rarity": "Secret Rare"}}]
    assert _dati_carta({"name": "Shanks"}, offerte)["rarita"] == "Secret Rare"


def test_reverse_e_prima_edizione_non_fanno_il_prezzo_base():
    from app.prezzi.riepilogo import riepiloga_offerte

    def offerta(cents, **varianti):
        return {
            "price": {"cents": cents, "currency": "EUR"},
            "properties_hash": {"pokemon_language": "en", "condition": "Near Mint", **varianti},
        }

    (riga,) = riepiloga_offerte(
        [
            offerta(100, pokemon_reverse=False, first_edition=False),
            offerta(120),
            offerta(9000, first_edition=True),
            offerta(500, pokemon_reverse=True),
            offerta(700, signed=True),
            offerta(800, altered=True),
        ]
    )
    assert riga.n_offerte == 2 and float(riga.massimo) == 1.2
    # Solo varianti: niente prezzo base, meglio di uno sbagliato
    assert riepiloga_offerte([offerta(9000, first_edition=True)]) == []
