from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import Base, Carta, Gioco, PrezzoGiornaliero, SetCarte
from app.main import app

OGGI = date(2026, 10, 25)
IERI = date(2026, 10, 24)


def prezzo(carta, giorno, lingua, condizione, originale, n, mediana, fonte="cardtrader"):
    return PrezzoGiornaliero(
        carta=carta,
        data=giorno,
        lingua=lingua,
        condizione=condizione,
        condizione_originale=originale,
        fonte=fonte,
        n_offerte=n,
        prezzo_min=Decimal("0.11"),
        prezzo_mediana=Decimal(mediana),
        prezzo_max=Decimal("9.99"),
    )


@pytest.fixture
def db():
    motore = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(motore)
    with Session(motore) as sessione:
        gioco = Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15)
        op01 = SetCarte(gioco=gioco, codice="op01", nome="OP-01: Romance Dawn")
        op02 = SetCarte(gioco=gioco, codice="op02", nome="OP-02: Paramount War")
        kid = Carta(
            set_carte=op01,
            codice="OP01-051",
            nome='Eustass"Captain"Kid',
            rarita="Super Rare",
            versione="Fixed Reprint",
            cardmarket_ids=[690858],
            tcgplayer_id="454575",
            cardtrader_id=244562,
        )
        law = Carta(set_carte=op01, codice="OP01-047", nome="Trafalgar Law", rarita="Super Rare")
        nami = Carta(set_carte=op02, codice="OP02-036", nome="Nami", rarita="Rare")
        senza_prezzi = Carta(set_carte=op02, codice="OP02-099", nome="Carta 100%_rara")
        sessione.add_all([gioco, op01, op02, kid, law, nami, senza_prezzi])
        sessione.add_all(
            [
                # Oggi: Kid ha Near Mint (due righe: Mint e Near Mint) e altre condizioni
                prezzo(kid, OGGI, "en", "NM", "Near Mint", 81, "1.08"),
                prezzo(kid, OGGI, "en", "NM", "Mint", 3, "9.99"),
                prezzo(kid, OGGI, "ja", "NM", "Near Mint", 96, "0.45"),
                prezzo(kid, OGGI, "en", "EX", "Slightly Played", 20, "0.80"),
                prezzo(kid, OGGI, "en", "GD", "Moderately Played", 5, "0.50"),
                # Ieri: lo storico
                prezzo(kid, IERI, "en", "NM", "Near Mint", 70, "1.20"),
                prezzo(law, OGGI, "en", "NM", "Near Mint", 88, "1.10"),
                prezzo(nami, OGGI, "en", "EX", "Slightly Played", 4, "0.30"),  # nessun NM
            ]
        )
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_elenco_set_con_conteggio(client):
    r = client.get("/api/set")
    assert r.status_code == 200
    assert r.json() == [
        {"codice": "op01", "nome": "OP-01: Romance Dawn", "gioco": "onepiece", "n_carte": 2},
        {"codice": "op02", "nome": "OP-02: Paramount War", "gioco": "onepiece", "n_carte": 2},
    ]


def test_lista_carte_con_prezzi_near_mint(client):
    corpo = client.get("/api/carte").json()
    assert corpo["totale"] == 4
    assert corpo["ultimo_aggiornamento"] == "2026-10-25"
    per_codice = {c["codice"]: c for c in corpo["carte"]}
    # Per l'inglese vince la riga NM con più offerte (Near Mint 81, non Mint 3)
    assert per_codice["OP01-051"]["prezzi_nm"] == {"en": 1.08, "ja": 0.45}
    assert per_codice["OP01-047"]["prezzi_nm"] == {"en": 1.10}
    assert per_codice["OP02-036"]["prezzi_nm"] == {}  # ha prezzi, ma non Near Mint
    assert per_codice["OP01-051"]["set"] == {"codice": "op01", "nome": "OP-01: Romance Dawn"}


def test_lista_ordinata_per_set_e_codice(client):
    codici = [c["codice"] for c in client.get("/api/carte").json()["carte"]]
    assert codici == ["OP01-047", "OP01-051", "OP02-036", "OP02-099"]


def test_ricerca_per_nome_e_per_codice(client):
    assert [c["codice"] for c in client.get("/api/carte", params={"q": "law"}).json()["carte"]] == [
        "OP01-047"
    ]
    assert [
        c["nome"] for c in client.get("/api/carte", params={"q": "op02-036"}).json()["carte"]
    ] == ["Nami"]


def test_ricerca_tratta_percento_e_underscore_come_testo(client):
    corpo = client.get("/api/carte", params={"q": "100%_"}).json()
    assert [c["codice"] for c in corpo["carte"]] == ["OP02-099"]
    assert client.get("/api/carte", params={"q": "%"}).json()["totale"] == 1


def test_filtro_per_set(client):
    corpo = client.get("/api/carte", params={"set": "OP02"}).json()
    assert corpo["totale"] == 2
    assert {c["codice"] for c in corpo["carte"]} == {"OP02-036", "OP02-099"}


def test_solo_con_prezzi(client):
    corpo = client.get("/api/carte", params={"con_prezzi": True}).json()
    assert corpo["totale"] == 3
    assert "OP02-099" not in {c["codice"] for c in corpo["carte"]}


def test_paginazione(client):
    prima = client.get("/api/carte", params={"limite": 3}).json()
    seconda = client.get("/api/carte", params={"limite": 3, "offset": 3}).json()
    assert prima["totale"] == seconda["totale"] == 4
    assert len(prima["carte"]) == 3 and len(seconda["carte"]) == 1


def test_parametri_non_validi(client):
    assert client.get("/api/carte", params={"limite": 0}).status_code == 422
    assert client.get("/api/carte", params={"limite": 1000}).status_code == 422
    assert client.get("/api/carte", params={"offset": -1}).status_code == 422


def test_scheda_carta_con_prezzi_e_storico(client):
    lista = client.get("/api/carte", params={"q": "OP01-051"}).json()["carte"]
    corpo = client.get(f"/api/carte/{lista[0]['id']}").json()

    assert (corpo["codice"], corpo["nome"], corpo["versione"]) == (
        "OP01-051",
        'Eustass"Captain"Kid',
        "Fixed Reprint",
    )
    assert corpo["gioco"] == "One Piece"
    assert corpo["cardmarket_ids"] == [690858]
    assert corpo["tcgplayer_id"] == "454575"

    # Prezzi dell'ultimo giorno, ordinati per lingua e poi da NM in giù
    righe = [(p["lingua"], p["condizione"], p["condizione_originale"]) for p in corpo["prezzi"]]
    assert righe == [
        ("en", "NM", "Mint"),
        ("en", "NM", "Near Mint"),
        ("en", "EX", "Slightly Played"),
        ("en", "GD", "Moderately Played"),
        ("ja", "NM", "Near Mint"),
    ]
    assert all(p["data"] == "2026-10-25" for p in corpo["prezzi"])
    near_mint = next(
        p
        for p in corpo["prezzi"]
        if p["condizione_originale"] == "Near Mint" and p["lingua"] == "en"
    )
    assert (near_mint["minimo"], near_mint["mediana"], near_mint["massimo"]) == (0.11, 1.08, 9.99)

    # Storico: un punto al giorno per lingua, solo Near Mint, ordinato per data
    assert [(s["data"], s["lingua"], s["mediana"]) for s in corpo["storico_nm"]] == [
        ("2026-10-24", "en", 1.20),
        ("2026-10-25", "en", 1.08),
        ("2026-10-25", "ja", 0.45),
    ]


def test_scheda_carta_senza_prezzi(client):
    lista = client.get("/api/carte", params={"q": "100%"}).json()["carte"]
    corpo = client.get(f"/api/carte/{lista[0]['id']}").json()
    assert corpo["prezzi"] == [] and corpo["storico_nm"] == []


def test_scheda_carta_inesistente(client):
    r = client.get("/api/carte/99999")
    assert r.status_code == 404


def test_cors_consente_il_frontend_locale(client):
    r = client.get("/api/set", headers={"Origin": "http://localhost:3000"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    altro = client.get("/api/set", headers={"Origin": "http://sito-qualunque.example"})
    assert "access-control-allow-origin" not in altro.headers
