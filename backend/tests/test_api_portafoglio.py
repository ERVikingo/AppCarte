from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import Base, Carta, Gioco, SetCarte, Ubicazione, Utente, Vendita
from app.main import app
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"


@pytest.fixture(autouse=True)
def chiave(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", CHIAVE_DI_PROVA)


@pytest.fixture
def db():
    motore = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15)
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        kid = Carta(set_carte=op01, codice="OP01-051", nome='Eustass"Captain"Kid')
        sessione.add_all([gioco, op01, kid])
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _utente(db: Session, email: str) -> Utente:
    utente = Utente(email=email, password_hash=None)
    db.add(utente)
    db.commit()
    return utente


def _intestazione(utente: Utente) -> dict[str, str]:
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


def _acquisto(carta_id: int, **campi) -> dict:
    dati = {
        "carta_id": carta_id,
        "quantita": 2,
        "lingua": "en",
        "condizione": "NM",
        "costo_unitario": "10.00",
        "spese": "3.50",
        "data_acquisto": "2026-10-01",
    }
    dati.update(campi)
    return dati


def test_aggiungi_calcola_il_costo_totale(client, db):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()

    risposta = client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(utente)
    )

    assert risposta.status_code == 201
    dati = risposta.json()
    assert Decimal(dati["costo_unitario"]) == Decimal("10.00")
    assert Decimal(dati["spese"]) == Decimal("3.50")
    assert Decimal(dati["costo_totale"]) == Decimal("23.50")  # 2 * 10 + 3.50
    assert dati["codice"] == "OP01-051"
    assert dati["copie_vendute"] == 0


def test_richiede_l_accesso(client, db):
    carta = db.query(Carta).one()

    risposta = client.post("/api/portafoglio/acquisti", json=_acquisto(carta.id))

    assert risposta.status_code == 401


def test_rifiuta_lingua_e_condizione_sconosciute(client, db):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()

    lingua = client.post(
        "/api/portafoglio/acquisti",
        json=_acquisto(carta.id, lingua="xx"),
        headers=_intestazione(utente),
    )
    condizione = client.post(
        "/api/portafoglio/acquisti",
        json=_acquisto(carta.id, condizione="ZZ"),
        headers=_intestazione(utente),
    )

    assert lingua.status_code == 422
    assert condizione.status_code == 422


def test_rifiuta_una_lingua_in_cui_il_gioco_non_esiste(client, db):
    # One Piece Card Game non è mai uscito in italiano (giochi.yaml).
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()

    italiano = client.post(
        "/api/portafoglio/acquisti",
        json=_acquisto(carta.id, lingua="it"),
        headers=_intestazione(utente),
    )
    giapponese = client.post(
        "/api/portafoglio/acquisti",
        json=_acquisto(carta.id, lingua="ja"),
        headers=_intestazione(utente),
    )

    assert italiano.status_code == 422
    assert "italiano" in italiano.json()["detail"]
    assert giapponese.status_code == 201


@pytest.mark.parametrize(
    "campi",
    [
        {"quantita": 0},
        {"costo_unitario": "-1"},
        {"spese": "-0.01"},
        {"costo_unitario": "1.001"},  # più di due decimali
    ],
)
def test_rifiuta_valori_non_validi(client, db, campi):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()

    risposta = client.post(
        "/api/portafoglio/acquisti",
        json=_acquisto(carta.id, **campi),
        headers=_intestazione(utente),
    )

    assert risposta.status_code == 422


def test_non_accetta_ubicazione_di_un_altro_utente(client, db):
    io = _utente(db, "io@example.com")
    altro = _utente(db, "altro@example.com")
    cassetto = Ubicazione(utente=altro, nome="Cassetto", tipo="scatola")
    db.add(cassetto)
    db.commit()
    carta = db.query(Carta).one()

    risposta = client.post(
        "/api/portafoglio/acquisti",
        json=_acquisto(carta.id, ubicazione_id=cassetto.id),
        headers=_intestazione(io),
    )

    assert risposta.status_code == 422


def test_elenco_mostra_solo_gli_acquisti_dell_utente(client, db):
    io = _utente(db, "io@example.com")
    altro = _utente(db, "altro@example.com")
    carta = db.query(Carta).one()
    client.post("/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(io))
    client.post("/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(altro))

    risposta = client.get("/api/portafoglio/acquisti", headers=_intestazione(io))

    assert risposta.status_code == 200
    assert len(risposta.json()) == 1


def test_non_si_modifica_l_acquisto_di_un_altro_utente(client, db):
    io = _utente(db, "io@example.com")
    altro = _utente(db, "altro@example.com")
    carta = db.query(Carta).one()
    creato = client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(altro)
    ).json()

    risposta = client.put(
        f"/api/portafoglio/acquisti/{creato['id']}",
        json=_acquisto(carta.id, quantita=5),
        headers=_intestazione(io),
    )

    assert risposta.status_code == 404


def test_modifica_aggiorna_l_acquisto(client, db):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()
    creato = client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(utente)
    ).json()

    risposta = client.put(
        f"/api/portafoglio/acquisti/{creato['id']}",
        json=_acquisto(carta.id, quantita=4, note="regalo"),
        headers=_intestazione(utente),
    )

    assert risposta.status_code == 200
    assert risposta.json()["quantita"] == 4
    assert risposta.json()["note"] == "regalo"


def test_modifica_non_scende_sotto_le_copie_vendute(client, db):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()
    creato = client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(utente)
    ).json()
    db.add(
        Vendita(
            posizione_id=creato["id"],
            quantita=2,
            prezzo_unitario=Decimal("15"),
            data_vendita=date(2026, 10, 10),
        )
    )
    db.commit()

    risposta = client.put(
        f"/api/portafoglio/acquisti/{creato['id']}",
        json=_acquisto(carta.id, quantita=1),
        headers=_intestazione(utente),
    )

    assert risposta.status_code == 409


def test_elimina_senza_vendite(client, db):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()
    creato = client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(utente)
    ).json()

    risposta = client.delete(
        f"/api/portafoglio/acquisti/{creato['id']}", headers=_intestazione(utente)
    )

    assert risposta.status_code == 204
    elenco = client.get("/api/portafoglio/acquisti", headers=_intestazione(utente))
    assert elenco.json() == []


def test_non_elimina_un_acquisto_con_vendite(client, db):
    utente = _utente(db, "a@example.com")
    carta = db.query(Carta).one()
    creato = client.post(
        "/api/portafoglio/acquisti", json=_acquisto(carta.id), headers=_intestazione(utente)
    ).json()
    db.add(
        Vendita(
            posizione_id=creato["id"],
            quantita=1,
            prezzo_unitario=Decimal("15"),
            data_vendita=date(2026, 10, 10),
        )
    )
    db.commit()

    risposta = client.delete(
        f"/api/portafoglio/acquisti/{creato['id']}", headers=_intestazione(utente)
    )

    assert risposta.status_code == 409
