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
    Utente,
    Vendita,
)
from app.main import app
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
OGGI = date(2026, 10, 28)
URL = "/api/portafoglio/riepilogo"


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
        "lingua": "en",
        "condizione": "NM",
        "costo_unitario": Decimal("10.00"),
        "spese": Decimal("3.50"),
        "data_acquisto": date(2026, 10, 1),
    }
    dati.update(campi)
    posizione = PosizionePortafoglio(**dati)
    db.add(posizione)
    db.commit()
    return posizione


def _prezzo(db: Session, mediana="15.00", n=20, data=OGGI, lingua="en", condizione="NM", **campi):
    dati = {
        "carta_id": db.query(Carta).one().id,
        "data": data,
        "lingua": lingua,
        "condizione": condizione,
        "condizione_originale": campi.pop("condizione_originale", "Near Mint"),
        "fonte": "cardtrader",
        "n_offerte": n,
        "prezzo_min": Decimal(mediana) / 2,
        "prezzo_mediana": Decimal(mediana),
        "prezzo_max": Decimal(mediana) * 2,
    }
    dati.update(campi)
    db.add(PrezzoGiornaliero(**dati))
    db.commit()


def test_richiede_l_accesso(client):
    assert client.get(URL).status_code == 401


def test_portafoglio_vuoto(client, db):
    utente = _utente(db)

    risposta = client.get(URL, headers=_intestazione(utente))

    assert risposta.status_code == 200
    dati = risposta.json()
    assert dati["n_posizioni"] == 0
    assert Decimal(dati["valore_totale"]) == 0
    assert dati["righe"] == []


def test_valore_costo_e_profitto(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "15.00")

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert Decimal(dati["costo_totale"]) == Decimal("23.50")
    assert Decimal(dati["valore_totale"]) == Decimal("30.00")
    assert Decimal(dati["profitto_latente"]) == Decimal("6.50")
    assert Decimal(dati["profitto_latente_percentuale"]) == Decimal("27.7")
    riga = dati["righe"][0]
    assert riga["codice"] == "OP01-051"
    assert riga["copie"] == 2
    assert Decimal(riga["prezzo_unitario"]) == Decimal("15.00")
    assert riga["affidabilita"] == "alta"
    assert riga["avvisi"] == []


def test_solo_le_posizioni_dell_utente(client, db):
    io = _utente(db, "io@example.com")
    altro = _utente(db, "altro@example.com")
    _acquisto(db, altro)
    _prezzo(db)

    dati = client.get(URL, headers=_intestazione(io)).json()

    assert dati["n_posizioni"] == 0


def test_le_copie_vendute_non_contano(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente, quantita=4, spese=Decimal("8.00"))
    db.add(
        Vendita(
            posizione_id=posizione.id,
            quantita=1,
            prezzo_unitario=Decimal("20"),
            data_vendita=date(2026, 10, 10),
        )
    )
    db.commit()
    _prezzo(db, "20.00")

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert dati["n_copie"] == 3
    assert Decimal(dati["costo_totale"]) == Decimal("36.00")
    assert Decimal(dati["valore_totale"]) == Decimal("60.00")


def test_senza_prezzo_la_posizione_e_segnalata(client, db):
    utente = _utente(db)
    _acquisto(db, utente)

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert dati["n_senza_prezzo"] == 1
    assert dati["righe"][0]["valore"] is None
    assert dati["righe"][0]["avvisi"] == ["senza_prezzo"]
    assert Decimal(dati["profitto_latente"]) == 0


def test_senza_condizione_usa_near_mint_e_lo_segnala(client, db):
    utente = _utente(db)
    _acquisto(db, utente, condizione=None)
    _prezzo(db, "15.00")

    riga = client.get(URL, headers=_intestazione(utente)).json()["righe"][0]

    assert riga["condizione"] is None and riga["condizione_usata"] == "NM"
    assert Decimal(riga["valore"]) == Decimal("30.00")
    assert "condizione_ipotizzata" in riga["avvisi"]


def test_non_usa_il_prezzo_di_un_altra_lingua_o_condizione(client, db):
    utente = _utente(db)
    _acquisto(db, utente, lingua="en", condizione="NM")
    _prezzo(db, "99.00", lingua="ja")
    _prezzo(db, "99.00", condizione="EX", condizione_originale="Excellent")

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert dati["n_senza_prezzo"] == 1


def test_usa_il_prezzo_piu_recente(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "10.00", data=OGGI - timedelta(days=2))
    _prezzo(db, "15.00", data=OGGI)

    riga = client.get(URL, headers=_intestazione(utente)).json()["righe"][0]

    assert Decimal(riga["prezzo_unitario"]) == Decimal("15.00")
    assert riga["data_prezzo"] == OGGI.isoformat()


def test_a_parita_di_giorno_vince_la_riga_con_piu_offerte(client, db):
    # Mint e Near Mint finiscono entrambe come NM: si prende quella su più offerte
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "40.00", n=1, condizione_originale="Mint")
    _prezzo(db, "15.00", n=30, condizione_originale="Near Mint")

    riga = client.get(URL, headers=_intestazione(utente)).json()["righe"][0]

    assert Decimal(riga["prezzo_unitario"]) == Decimal("15.00")
    assert riga["n_offerte"] == 30


def test_ignora_i_prezzi_troppo_vecchi(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "15.00", data=OGGI)
    # Stessa carta, ma un'altra lingua con prezzo di tre mesi fa
    _acquisto(db, utente, lingua="ja")
    _prezzo(db, "9.00", lingua="ja", data=OGGI - timedelta(days=90))

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert dati["n_senza_prezzo"] == 1


def test_commissione_personalizzata(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "15.00")

    dati = client.get(URL, params={"commissione": "0.2"}, headers=_intestazione(utente)).json()

    assert Decimal(dati["commissione"]) == Decimal("0.2")
    assert Decimal(dati["valore_netto"]) == Decimal("24.00")  # 30 - 20%
    assert Decimal(dati["profitto_latente_netto"]) == Decimal("0.50")  # 24 - 23,50


def test_commissione_predefinita_del_dieci_per_cento(client, db):
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, "15.00")

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert Decimal(dati["valore_netto"]) == Decimal("27.00")


@pytest.mark.parametrize("valore", ["-0.1", "0.51", "1", "abc"])
def test_rifiuta_commissioni_non_valide(client, db, valore):
    utente = _utente(db)

    risposta = client.get(URL, params={"commissione": valore}, headers=_intestazione(utente))

    assert risposta.status_code == 422


def test_il_valore_usa_il_prezzo_di_mercato_non_la_mediana(client, db):
    # Sogeking: mediana 35,52 € gonfiata dalle offerte care, mercato sui 20 €
    utente = _utente(db)
    _acquisto(db, utente)
    _prezzo(db, mediana="35.52", prezzo_mercato=Decimal("21.00"))

    dati = client.get(URL, headers=_intestazione(utente)).json()

    assert Decimal(dati["righe"][0]["prezzo_unitario"]) == Decimal("21.00")
    assert Decimal(dati["valore_totale"]) == Decimal("42.00")  # 2 copie
