from datetime import date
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
    DesiderioWishlist,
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
OGGI = date(2026, 10, 27)
ORIGINALI = {"NM": "Near Mint", "EX": "Slightly Played", "GD": "Moderately Played"}


@pytest.fixture(autouse=True)
def chiave(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", CHIAVE_DI_PROVA)


def prezzo(carta, lingua, valore, condizione="NM"):
    return PrezzoGiornaliero(
        carta=carta,
        data=OGGI,
        lingua=lingua,
        condizione=condizione,
        condizione_originale=ORIGINALI[condizione],
        fonte="cardtrader",
        n_offerte=10,
        prezzo_min=Decimal("0.10"),
        prezzo_mediana=Decimal(valore),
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
        shanks = Carta(set_carte=op01, codice="OP01-120", nome="Shanks")
        zoro = Carta(set_carte=op01, codice="OP01-025", nome="Zoro")
        nami = Carta(set_carte=op01, codice="OP01-016", nome="Nami")
        sessione.add_all(
            [
                gioco,
                op01,
                shanks,
                zoro,
                nami,
                prezzo(shanks, "en", "40.00"),
                prezzo(shanks, "en", "30.00", "EX"),
                prezzo(zoro, "ja", "5.00"),
                prezzo(nami, "en", "8.00"),
                prezzo(nami, "ja", "2.00"),
            ]
        )
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _carta(db, nome):
    return db.query(Carta).filter_by(nome=nome).one()


def _utente(db, email="a@example.com", nome="Re dei Pirati"):
    utente = Utente(email=email, nome=nome)
    db.add(utente)
    db.commit()
    return utente


def _compra(db, utente, carta, quantita, lingua="en", condizione="NM"):
    posizione = PosizionePortafoglio(
        utente_id=utente.id,
        carta_id=carta.id,
        quantita=quantita,
        lingua=lingua,
        condizione=condizione,
        costo_unitario=Decimal("1.00"),
    )
    db.add(posizione)
    db.commit()
    return posizione


def _h(utente):
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


def test_doppioni_sono_le_copie_in_piu_della_stessa_carta_e_lingua(client, db):
    utente = _utente(db)
    _compra(db, utente, _carta(db, "Shanks"), 2, condizione="NM")
    _compra(db, utente, _carta(db, "Shanks"), 1, condizione="EX")
    _compra(db, utente, _carta(db, "Zoro"), 1, lingua="ja")  # una sola: non è un doppione
    _compra(db, utente, _carta(db, "Zoro"), 1, lingua="en")  # altra lingua: carta diversa

    dati = client.get("/api/fiera", headers=_h(utente)).json()

    assert [(d["nome"], d["copie"], d["copie_totali"]) for d in dati["doppioni"]] == [
        ("Shanks", 2, 3)
    ]
    # Si tiene la copia migliore: il doppione è valutato nella condizione peggiore.
    assert dati["doppioni"][0]["condizione"] == "EX"
    assert Decimal(dati["doppioni"][0]["prezzo"]) == Decimal("30.00")
    assert Decimal(dati["valore_doppioni"]) == Decimal("60.00")
    assert dati["nome"] == "Re dei Pirati"


def test_le_copie_vendute_non_contano(client, db):
    utente = _utente(db)
    posizione = _compra(db, utente, _carta(db, "Shanks"), 2)
    db.add(
        Vendita(
            posizione_id=posizione.id, quantita=1, prezzo_unitario=Decimal("40"), data_vendita=OGGI
        )
    )
    db.commit()

    assert client.get("/api/fiera", headers=_h(utente)).json()["doppioni"] == []


def test_cercati_dalla_wishlist_con_prezzo_e_target(client, db):
    utente = _utente(db)
    db.add_all(
        [
            DesiderioWishlist(
                utente_id=utente.id, carta_id=_carta(db, "Nami").id, prezzo_target=Decimal("3")
            ),
            DesiderioWishlist(utente_id=utente.id, carta_id=_carta(db, "Zoro").id, lingua="ja"),
        ]
    )
    db.commit()

    cercati = client.get("/api/fiera", headers=_h(utente)).json()["cercati"]

    nami = cercati[0]  # sotto target: in cima
    assert nami["nome"] == "Nami"
    assert nami["lingua"] is None and nami["lingua_prezzo"] == "ja"
    assert Decimal(nami["prezzo"]) == Decimal("2.00")
    assert nami["sotto_target"] is True
    assert cercati[1]["nome"] == "Zoro"


def test_condivisione_pubblica_senza_dati_privati(client, db):
    utente = _utente(db)
    _compra(db, utente, _carta(db, "Shanks"), 2)
    db.add(
        DesiderioWishlist(
            utente_id=utente.id,
            carta_id=_carta(db, "Nami").id,
            prezzo_target=Decimal("3"),
            note="la compro al massimo a 3",
        )
    )
    db.commit()

    link = client.post("/api/fiera/condivisione", headers=_h(utente)).json()
    assert len(link["token"]) >= 20
    assert (
        client.get("/api/fiera", headers=_h(utente)).json()["condivisione"]["token"]
        == (link["token"])
    )

    condivisa = client.get(f"/api/fiera/condivisa/{link['token']}")  # senza accesso
    assert condivisa.status_code == 200
    dati = condivisa.json()
    assert dati["nome"] == "Re dei Pirati"
    assert [d["nome"] for d in dati["doppioni"]] == ["Shanks"]
    assert [c["nome"] for c in dati["cercati"]] == ["Nami"]
    testo = condivisa.text
    for privato in ("a@example.com", "prezzo_target", "la compro", "costo", "sotto_target"):
        assert privato not in testo


def test_nome_mancante_non_mostra_l_email(client, db):
    utente = _utente(db, nome=None)
    token = client.post("/api/fiera/condivisione", headers=_h(utente)).json()["token"]
    dati = client.get(f"/api/fiera/condivisa/{token}").json()
    assert dati["nome"] == "Un collezionista"


def test_rigenerare_o_togliere_il_link_spegne_quello_vecchio(client, db):
    utente = _utente(db)
    vecchio = client.post("/api/fiera/condivisione", headers=_h(utente)).json()["token"]
    nuovo = client.post("/api/fiera/condivisione", headers=_h(utente)).json()["token"]
    assert nuovo != vecchio
    assert client.get(f"/api/fiera/condivisa/{vecchio}").status_code == 404
    assert client.get(f"/api/fiera/condivisa/{nuovo}").status_code == 200

    assert client.delete("/api/fiera/condivisione", headers=_h(utente)).status_code == 204
    assert client.get(f"/api/fiera/condivisa/{nuovo}").status_code == 404
    assert client.get("/api/fiera", headers=_h(utente)).json()["condivisione"] is None


def test_serve_l_accesso_e_ognuno_vede_la_sua(client, db):
    mario, luigi = _utente(db, "mario@example.com"), _utente(db, "luigi@example.com")
    _compra(db, mario, _carta(db, "Shanks"), 3)

    assert client.get("/api/fiera").status_code == 401
    assert client.get("/api/fiera", headers=_h(luigi)).json()["doppioni"] == []
    assert client.get("/api/fiera/condivisa/inventato").status_code == 404
