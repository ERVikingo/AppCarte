from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import Base, Carta, Gioco, PrezzoGiornaliero, SetCarte, Utente
from app.main import app
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
OGGI = date(2026, 10, 27)


@pytest.fixture(autouse=True)
def chiave(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", CHIAVE_DI_PROVA)


def prezzo(carta, lingua, mediana, condizione="NM", n=10, giorno=OGGI):
    return PrezzoGiornaliero(
        carta=carta,
        data=giorno,
        lingua=lingua,
        condizione=condizione,
        condizione_originale={"NM": "Near Mint", "EX": "Slightly Played"}[condizione],
        fonte="cardtrader",
        n_offerte=n,
        prezzo_min=Decimal("0.10"),
        prezzo_mediana=Decimal(mediana),
        prezzo_max=Decimal("999"),
    )


@pytest.fixture
def db():
    motore = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece Card Game", cardtrader_id=15)
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        shanks = Carta(set_carte=op01, codice="OP01-120", nome="Shanks", rarita="Secret Rare")
        sessione.add_all(
            [
                gioco,
                op01,
                shanks,
                prezzo(shanks, "en", "10.15"),
                prezzo(shanks, "ja", "3.18"),
                prezzo(shanks, "ja", "20.17", condizione="EX", n=1),
            ]
        )
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _utente(db, email):
    utente = Utente(email=email)
    db.add(utente)
    db.commit()
    return utente


def _h(utente):
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


def _shanks(db):
    return db.query(Carta).one().id


def test_aggiunge_e_mostra_il_prezzo_attuale(client, db):
    utente = _utente(db, "a@example.com")
    r = client.post(
        "/api/wishlist",
        json={"carta_id": _shanks(db), "lingua": "en", "prezzo_target": "12.00"},
        headers=_h(utente),
    )
    assert r.status_code == 201
    voce = r.json()
    assert voce["nome"] == "Shanks"
    assert Decimal(voce["prezzo_attuale"]) == Decimal("10.15")
    assert voce["lingua_prezzo"] == "en"
    assert voce["sotto_target"] is True  # 10,15 <= 12
    assert Decimal(voce["distanza_percentuale"]) == Decimal("-15.4")


def test_qualsiasi_lingua_prende_la_piu_economica(client, db):
    utente = _utente(db, "a@example.com")
    r = client.post(
        "/api/wishlist",
        json={"carta_id": _shanks(db), "prezzo_target": "2.00"},
        headers=_h(utente),
    )
    voce = r.json()
    assert voce["lingua"] is None
    assert voce["lingua_prezzo"] == "ja"
    assert Decimal(voce["prezzo_attuale"]) == Decimal("3.18")
    assert voce["sotto_target"] is False


def test_condizione_scelta_usa_il_suo_prezzo(client, db):
    utente = _utente(db, "a@example.com")
    voce = client.post(
        "/api/wishlist",
        json={"carta_id": _shanks(db), "lingua": "ja", "condizione": "EX"},
        headers=_h(utente),
    ).json()
    assert Decimal(voce["prezzo_attuale"]) == Decimal("20.17")
    assert voce["sotto_target"] is False  # senza target non c'è "sotto"
    assert voce["distanza_percentuale"] is None


def test_elenco_prima_le_carte_sotto_target(client, db):
    utente = _utente(db, "a@example.com")
    carta = _shanks(db)
    client.post("/api/wishlist", json={"carta_id": carta, "lingua": "en"}, headers=_h(utente))
    client.post(
        "/api/wishlist",
        json={"carta_id": carta, "lingua": "ja", "prezzo_target": "5"},
        headers=_h(utente),
    )
    elenco = client.get("/api/wishlist", headers=_h(utente)).json()
    assert elenco["n_voci"] == 2
    assert elenco["n_sotto_target"] == 1
    assert [v["lingua"] for v in elenco["voci"]] == ["ja", "en"]


def test_rifiuta_doppioni_e_lingue_che_non_esistono(client, db):
    utente = _utente(db, "a@example.com")
    carta = _shanks(db)
    prima = client.post("/api/wishlist", json={"carta_id": carta}, headers=_h(utente))
    doppia = client.post("/api/wishlist", json={"carta_id": carta}, headers=_h(utente))
    italiano = client.post(
        "/api/wishlist", json={"carta_id": carta, "lingua": "it"}, headers=_h(utente)
    )
    assert prima.status_code == 201
    assert doppia.status_code == 409
    assert italiano.status_code == 422
    assert "italiano" in italiano.json()["detail"]


@pytest.mark.parametrize(
    "campi",
    [{"carta_id": 999}, {"prezzo_target": "-1"}, {"condizione": "ZZ"}, {"prezzo_target": "1.001"}],
)
def test_rifiuta_dati_non_validi(client, db, campi):
    utente = _utente(db, "a@example.com")
    dati = {"carta_id": _shanks(db), **campi}
    assert client.post("/api/wishlist", json=dati, headers=_h(utente)).status_code == 422


def test_modifica_e_toglie(client, db):
    utente = _utente(db, "a@example.com")
    voce = client.post(
        "/api/wishlist", json={"carta_id": _shanks(db), "lingua": "en"}, headers=_h(utente)
    ).json()
    modificata = client.put(
        f"/api/wishlist/{voce['id']}",
        json={"carta_id": voce["carta_id"], "lingua": "en", "prezzo_target": "11"},
        headers=_h(utente),
    )
    assert modificata.status_code == 200
    assert modificata.json()["sotto_target"] is True

    assert client.delete(f"/api/wishlist/{voce['id']}", headers=_h(utente)).status_code == 204
    assert client.get("/api/wishlist", headers=_h(utente)).json()["n_voci"] == 0


def test_ognuno_vede_solo_la_sua_wishlist(client, db):
    mario = _utente(db, "mario@example.com")
    luigi = _utente(db, "luigi@example.com")
    voce = client.post("/api/wishlist", json={"carta_id": _shanks(db)}, headers=_h(mario)).json()

    assert client.get("/api/wishlist", headers=_h(luigi)).json()["n_voci"] == 0
    assert client.delete(f"/api/wishlist/{voce['id']}", headers=_h(luigi)).status_code == 404
    assert client.get("/api/wishlist").status_code == 401
