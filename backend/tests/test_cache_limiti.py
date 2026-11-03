from datetime import date
from decimal import Decimal

import fakeredis
import pytest
import redis
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import cache as cache_modulo
from app import limite
from app.api.carte import get_db
from app.cache import CacheMemoria, CacheRedis, get_cache
from app.db.modelli import Base, Carta, Gioco, PrezzoGiornaliero, SetCarte
from app.limite import ContatoriInMemoria, get_contatori
from app.main import app

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-abbastanza-per-i-test-123456"
OGGI = date(2026, 10, 25)


@pytest.fixture
def db():
    motore = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15)
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        kid = Carta(set_carte=op01, codice="OP01-051", nome="Eustass Kid", rarita="Super Rare")
        sessione.add_all([gioco, op01, kid])
        sessione.add(
            PrezzoGiornaliero(
                carta=kid,
                data=OGGI,
                lingua="en",
                condizione="NM",
                condizione_originale="Near Mint",
                fonte="cardtrader",
                n_offerte=10,
                prezzo_min=Decimal("1.00"),
                prezzo_mediana=Decimal("1.50"),
                prezzo_max=Decimal("2.00"),
            )
        )
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db, monkeypatch):
    monkeypatch.setenv("SECRET_KEY", CHIAVE_DI_PROVA)
    app.dependency_overrides[get_db] = lambda: db
    contatori = ContatoriInMemoria()
    app.dependency_overrides[get_contatori] = lambda: contatori
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def con_cache(client):
    cache = CacheRedis(fakeredis.FakeRedis())
    app.dependency_overrides[get_cache] = lambda: cache
    yield client
    app.dependency_overrides.clear()


def aggiungi_carta(db: Session, codice: str) -> None:
    set_carte = db.query(SetCarte).filter_by(codice="op01").one()
    db.add(Carta(set_carte=set_carte, codice=codice, nome=f"Carta {codice}", rarita="Rare"))
    db.commit()


def test_risposta_di_ricerca_viene_dalla_cache(con_cache, db):
    primo = con_cache.get("/api/carte").json()
    aggiungi_carta(db, "OP01-099")

    # Stessa richiesta, stesso giorno dei prezzi: la risposta arriva dalla cache, non dal database.
    secondo = con_cache.get("/api/carte").json()
    assert secondo["totale"] == primo["totale"] == 1

    # Un parametro diverso è un'altra richiesta: si legge il database.
    assert con_cache.get("/api/carte?q=carta").json()["totale"] == 1


def test_scheda_viene_dalla_cache(con_cache, db):
    kid = db.query(Carta).filter_by(codice="OP01-051").one()
    primo = con_cache.get(f"/api/carte/{kid.id}").json()
    kid.nome = "Nome cambiato"
    db.commit()

    assert con_cache.get(f"/api/carte/{kid.id}").json()["nome"] == primo["nome"]


def test_nuovo_giorno_di_prezzi_non_usa_la_cache(con_cache, db):
    kid = db.query(Carta).filter_by(codice="OP01-051").one()
    con_cache.get(f"/api/carte/{kid.id}")
    kid.nome = "Nome nuovo"
    db.add(
        PrezzoGiornaliero(
            carta=kid,
            data=date(2026, 10, 26),
            lingua="en",
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=12,
            prezzo_min=Decimal("1.10"),
            prezzo_mediana=Decimal("1.60"),
            prezzo_max=Decimal("2.10"),
        )
    )
    db.commit()

    # L'aggiornamento giornaliero cambia il giorno nella chiave: la risposta è rifatta.
    assert con_cache.get(f"/api/carte/{kid.id}").json()["nome"] == "Nome nuovo"


def test_senza_cache_si_legge_sempre_il_database(client, db):
    assert client.get("/api/carte").json()["totale"] == 1
    aggiungi_carta(db, "OP01-099")
    assert client.get("/api/carte").json()["totale"] == 2


def test_catalogo_si_blocca_oltre_il_limite_per_ip(client, monkeypatch):
    monkeypatch.setattr(limite, "MAX_RICHIESTE_CATALOGO_IP", 3)
    for _ in range(3):
        assert client.get("/api/set").status_code == 200

    blocco = client.get("/api/set")
    assert blocco.status_code == 429
    assert int(blocco.headers["Retry-After"]) > 0


def test_limite_per_utente_non_blocca_gli_altri(client, monkeypatch):
    monkeypatch.setattr(limite, "MAX_RICHIESTE_UTENTE", 2)
    token_a = client.post(
        "/api/accesso/registrati",
        json={"email": "a@esempio.it", "password": "password-lunga-a", "consenso": True},
    ).json()["token"]
    token_b = client.post(
        "/api/accesso/registrati",
        json={"email": "b@esempio.it", "password": "password-lunga-b", "consenso": True},
    ).json()["token"]
    intestazione_a = {"Authorization": f"Bearer {token_a}"}
    intestazione_b = {"Authorization": f"Bearer {token_b}"}

    assert client.get("/api/accesso/io", headers=intestazione_a).status_code == 200
    assert client.get("/api/accesso/io", headers=intestazione_a).status_code == 200
    assert client.get("/api/accesso/io", headers=intestazione_a).status_code == 429

    # L'altro utente ha il suo contatore.
    assert client.get("/api/accesso/io", headers=intestazione_b).status_code == 200


def test_il_browser_puo_tenere_le_risposte_del_catalogo(client):
    risposta = client.get("/api/giochi")
    assert risposta.headers["cache-control"].startswith("public, max-age=60")


def test_giochi_set_e_rarita_vengono_dalla_cache(con_cache, db):
    percorsi = (
        "/api/giochi",
        "/api/set?gioco=onepiece&ordina=popolari",
        "/api/rarita?gioco=onepiece",
    )
    prima = [con_cache.get(p).json() for p in percorsi]
    assert prima[0][0]["n_carte"] == 1
    aggiungi_carta(db, "OP01-099")
    assert [con_cache.get(p).json() for p in percorsi] == prima


def test_senza_redis_le_risposte_stanno_nella_memoria(monkeypatch):
    monkeypatch.setattr(cache_modulo, "IN_MEMORIA", True)
    cache_modulo.cache_predefinita.cache_clear()
    assert isinstance(cache_modulo.cache_predefinita(), CacheMemoria)


def test_cache_in_memoria_restituisce_quello_che_ha_salvato():
    memoria = CacheMemoria()
    memoria.scrivi("a", {"x": [1, 2]}, 60)
    assert memoria.leggi("a") == {"x": [1, 2]}
    assert memoria.leggi("b") is None


def test_cache_in_memoria_dimentica_cio_che_e_scaduto():
    memoria = CacheMemoria()
    memoria.scrivi("a", 1, -1)
    assert memoria.leggi("a") is None


def test_cache_in_memoria_oltre_il_massimo_toglie_la_meno_usata():
    memoria = CacheMemoria(massimo=2)
    memoria.scrivi("a", 1, 60)
    memoria.scrivi("b", 2, 60)
    memoria.leggi("a")
    memoria.scrivi("c", 3, 60)
    assert memoria.leggi("b") is None
    assert memoria.leggi("a") == 1
    assert memoria.leggi("c") == 3


def test_ricorda_calcola_una_volta_sola_finche_non_scade(monkeypatch):
    monkeypatch.setattr(cache_modulo, "IN_MEMORIA", True)
    monkeypatch.setattr(cache_modulo, "_ricordati", {})
    calcoli = []

    def calcola():
        calcoli.append(1)
        return len(calcoli)

    assert cache_modulo.ricorda("x", 60, calcola) == 1
    assert cache_modulo.ricorda("x", 60, calcola) == 1
    assert cache_modulo.ricorda("scaduto", -1, calcola) == 2
    assert cache_modulo.ricorda("scaduto", -1, calcola) == 3


class RedisCheContaGliErrori:
    def __init__(self):
        self.chiamate = 0

    def get(self, _):
        self.chiamate += 1
        raise redis.ConnectionError("spento")


def test_dopo_un_errore_redis_non_si_richiama_subito():
    client_rotto = RedisCheContaGliErrori()
    cache = CacheRedis(client_rotto)
    assert cache.leggi("a") is None
    assert cache.leggi("a") is None
    cache.scrivi("a", 1, 60)
    assert client_rotto.chiamate == 1
