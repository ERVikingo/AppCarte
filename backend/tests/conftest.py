import pytest

from app import cache, limite


@pytest.fixture(autouse=True)
def senza_redis_vero(monkeypatch):
    """I test non toccano mai il Redis del file .env: cache e contatori restano in memoria.

    Così una risposta messa in cache da un test non finisce nel test successivo, e i limiti
    di richieste non si accumulano tra un test e l'altro.
    """
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(cache, "IN_MEMORIA", False)
    monkeypatch.setattr(limite, "_MEMORIA", limite.ContatoriInMemoria())
    cache.cache_predefinita.cache_clear()
    limite.contatori_predefiniti.cache_clear()
    yield
    cache.cache_predefinita.cache_clear()
    limite.contatori_predefiniti.cache_clear()
