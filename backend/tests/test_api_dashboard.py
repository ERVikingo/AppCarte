"""API usate dalla dashboard del portafoglio: dettaglio di un acquisto, righe del riepilogo con
i dati della carta, andamento del valore e privacy del profilo."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import (
    Base,
    Carta,
    Gioco,
    PosizionePortafoglio,
    PrezzoGiornaliero,
    SetCarte,
    Ubicazione,
    Utente,
    Vendita,
)
from app.main import app
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
OGGI = date(2026, 10, 28)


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
        shanks = Carta(
            set_carte=op01,
            codice="OP01-120",
            nome="Shanks",
            rarita="Secret Rare",
            immagine_url="https://esempio.it/preview_shanks.jpg",
        )
        sessione.add_all([gioco, op01, shanks])
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _utente(db: Session, email: str = "a@example.com") -> Utente:
    utente = Utente(email=email, password_hash=None)
    db.add(utente)
    db.commit()
    return utente


def _intestazione(utente: Utente) -> dict[str, str]:
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


def _acquisto(db: Session, utente: Utente, **campi) -> PosizionePortafoglio:
    dati = {
        "utente_id": utente.id,
        "carta_id": db.query(Carta).one().id,
        "quantita": 2,
        "lingua": "ja",
        "condizione": "NM",
        "costo_unitario": Decimal("4.50"),
        "spese": Decimal("1.20"),
        "data_acquisto": date(2026, 10, 27),
    }
    dati.update(campi)
    posizione = PosizionePortafoglio(**dati)
    db.add(posizione)
    db.commit()
    return posizione


def _prezzo(db: Session, mediana: str, data: date = OGGI, lingua="ja", n=20):
    db.add(
        PrezzoGiornaliero(
            carta_id=db.query(Carta).one().id,
            data=data,
            lingua=lingua,
            condizione="NM",
            condizione_originale="Near Mint",
            fonte="cardtrader",
            n_offerte=n,
            prezzo_min=Decimal(mediana) / 2,
            prezzo_mediana=Decimal(mediana),
            prezzo_max=Decimal(mediana) * 2,
        )
    )
    db.commit()


# ---- Dettaglio ----


def test_dettaglio_con_carta_valore_e_netto(client, db):
    utente = _utente(db)
    raccoglitore = Ubicazione(utente_id=utente.id, nome="Raccoglitore rosso", tipo="raccoglitore")
    db.add(raccoglitore)
    db.commit()
    posizione = _acquisto(db, utente, ubicazione_id=raccoglitore.id)
    _prezzo(db, "3.18")

    risposta = client.get(
        f"/api/portafoglio/acquisti/{posizione.id}/dettaglio", headers=_intestazione(utente)
    )

    assert risposta.status_code == 200
    dati = risposta.json()
    assert dati["nome"] == "Shanks"
    assert dati["rarita"] == "Secret Rare"
    assert dati["set_nome"] == "OP-01: Romance Dawn"
    assert dati["immagine_url"].endswith("preview_shanks.jpg")
    assert dati["ubicazione"] == "Raccoglitore rosso"
    assert dati["copie"] == 2
    assert Decimal(dati["costo_totale"]) == Decimal("10.20")  # 4,50 x 2 + 1,20
    valutazione = dati["valutazione"]
    assert Decimal(valutazione["prezzo_unitario"]) == Decimal("3.18")
    assert Decimal(valutazione["valore"]) == Decimal("6.36")
    assert Decimal(valutazione["profitto"]) == Decimal("-3.84")
    assert Decimal(valutazione["profitto_percentuale"]) == Decimal("-37.6")
    # Su Vinted chi vende non paga commissioni e la spedizione la paga chi compra
    assert dati["canale_netto"] == "vinted_it"
    assert Decimal(dati["netto"]) == Decimal("6.36")


def test_dettaglio_senza_prezzo(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)

    dati = client.get(
        f"/api/portafoglio/acquisti/{posizione.id}/dettaglio", headers=_intestazione(utente)
    ).json()

    assert dati["valutazione"]["valore"] is None
    assert "senza_prezzo" in dati["valutazione"]["avvisi"]
    assert dati["netto"] is None


def test_dettaglio_tutto_venduto(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)
    db.add(
        Vendita(
            posizione_id=posizione.id,
            quantita=2,
            prezzo_unitario=Decimal("6"),
            data_vendita=OGGI,
        )
    )
    db.commit()

    dati = client.get(
        f"/api/portafoglio/acquisti/{posizione.id}/dettaglio", headers=_intestazione(utente)
    ).json()

    assert dati["copie"] == 0
    assert dati["valutazione"] is None


def test_dettaglio_di_un_altro_utente_non_si_vede(client, db):
    mattia = _utente(db, "mattia@example.com")
    altro = _utente(db, "altro@example.com")
    posizione = _acquisto(db, mattia)

    risposta = client.get(
        f"/api/portafoglio/acquisti/{posizione.id}/dettaglio", headers=_intestazione(altro)
    )

    assert risposta.status_code == 404
    assert client.get(f"/api/portafoglio/acquisti/{posizione.id}/dettaglio").status_code == 401


# ---- Righe del riepilogo ----


def test_righe_del_riepilogo_hanno_i_dati_della_carta(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "3.18")

    riga = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()["righe"][
        0
    ]

    assert riga["immagine_url"].endswith("preview_shanks.jpg")
    assert riga["set_nome"] == "OP-01: Romance Dawn"
    assert riga["data_acquisto"] == "2026-10-27"
    assert riga["creato_il"] is not None
    assert riga["ubicazione"] is None


# ---- Andamento ----


def test_andamento_vuoto(client, db):
    utente = _utente(db)
    _prezzo(db, "3.18")

    dati = client.get("/api/portafoglio/andamento", headers=_intestazione(utente)).json()

    assert dati["punti"] == []
    assert dati["variazione"] is None


def test_andamento_giorno_per_giorno_e_variazione(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "2.00", data=OGGI - timedelta(days=40))  # fuori dai 30 giorni
    _prezzo(db, "3.00", data=OGGI - timedelta(days=20))
    _prezzo(db, "3.18", data=OGGI)

    dati = client.get("/api/portafoglio/andamento?giorni=30", headers=_intestazione(utente)).json()

    assert [p["data"] for p in dati["punti"]] == ["2026-10-08", "2026-10-28"]
    assert [Decimal(p["valore"]) for p in dati["punti"]] == [Decimal("6.00"), Decimal("6.36")]
    assert Decimal(dati["variazione"]) == Decimal("0.36")
    assert Decimal(dati["variazione_percentuale"]) == Decimal("6.0")


def test_andamento_ignora_le_carte_senza_prezzo_all_inizio(client, db):
    utente = _utente(db)
    _acquisto(db, utente)  # giapponese: prezzo dall'inizio
    _acquisto(db, utente, lingua="en", costo_unitario=Decimal("1"))  # inglese: solo oggi
    _prezzo(db, "3.00", data=OGGI - timedelta(days=10))
    _prezzo(db, "3.00", data=OGGI)
    _prezzo(db, "50.00", data=OGGI, lingua="en")

    dati = client.get("/api/portafoglio/andamento", headers=_intestazione(utente)).json()

    assert [p["n_valutate"] for p in dati["punti"]] == [1, 2]
    # L'inglese compare solo oggi: non è un guadagno del mercato
    assert Decimal(dati["variazione"]) == 0


def test_andamento_solo_delle_proprie_carte(client, db):
    mattia = _utente(db, "mattia@example.com")
    altro = _utente(db, "altro@example.com")
    _acquisto(db, mattia)
    _prezzo(db, "3.18")

    assert client.get("/api/portafoglio/andamento").status_code == 401
    dati = client.get("/api/portafoglio/andamento", headers=_intestazione(altro)).json()
    assert dati["punti"] == []


# ---- Privacy ----


def test_privacy_parte_privata_e_si_cambia(client, db):
    utente = _utente(db)
    intestazione = _intestazione(utente)
    assert client.get("/api/accesso/io", headers=intestazione).json()["privacy"] == {
        "valore_totale": "io",
        "portafoglio": "io",
        "acquisti": "io",
        "wishlist": "io",
        "doppioni": "io",
        "attivita": "io",
    }

    risposta = client.put(
        "/api/accesso/io/privacy",
        json={"valore_totale": "tutti", "acquisti": "io"},
        headers=intestazione,
    )

    assert risposta.status_code == 200
    assert risposta.json()["privacy"] == {
        "valore_totale": "tutti",
        "portafoglio": "io",
        "acquisti": "io",
        "wishlist": "io",
        "doppioni": "io",
        "attivita": "io",
    }
    assert (
        client.get("/api/accesso/io", headers=intestazione).json()["privacy"]["valore_totale"]
        == "tutti"
    )


def test_privacy_rifiuta_livelli_sconosciuti(client, db):
    intestazione = _intestazione(_utente(db))
    risposta = client.put(
        "/api/accesso/io/privacy", json={"valore_totale": "forse"}, headers=intestazione
    )
    assert risposta.status_code == 422


def test_privacy_richiede_l_accesso(client):
    assert client.put("/api/accesso/io/privacy", json={}).status_code == 401
