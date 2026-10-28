from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import Base, Carta, Gioco, PosizionePortafoglio, SetCarte, Utente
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
        "quantita": 4,
        "lingua": "en",
        "condizione": "NM",
        "costo_unitario": Decimal("10.00"),
        "spese": Decimal("8.00"),
        "data_acquisto": date(2026, 10, 1),
    }
    dati.update(campi)
    posizione = PosizionePortafoglio(**dati)
    db.add(posizione)
    db.commit()
    return posizione


def _vendita(**campi) -> dict:
    dati = {
        "quantita": 2,
        "prezzo_unitario": "20.00",
        "spese": "3.00",
        "data_vendita": "2026-10-20",
        "piattaforma": "vinted_it",
    }
    dati.update(campi)
    return dati


def _registra(client, utente, posizione, **campi):
    return client.post(
        f"/api/portafoglio/acquisti/{posizione.id}/vendite",
        json=_vendita(**campi),
        headers=_intestazione(utente),
    )


def test_registra_calcola_il_profitto_realizzato(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)

    risposta = _registra(client, utente, posizione)

    assert risposta.status_code == 201
    dati = risposta.json()
    assert Decimal(dati["ricavo"]) == Decimal("40.00")  # 2 x 20
    assert Decimal(dati["costo"]) == Decimal("24.00")  # 2 x 10 + 8 x 2/4
    assert Decimal(dati["profitto"]) == Decimal("13.00")  # 40 - 3 - 24
    assert Decimal(dati["profitto_percentuale"]) == Decimal("54.2")
    assert dati["codice"] == "OP01-051"


def test_richiede_l_accesso(client, db):
    posizione = _acquisto(db, _utente(db))

    senza_accesso = client.post(
        f"/api/portafoglio/acquisti/{posizione.id}/vendite", json=_vendita()
    )

    assert senza_accesso.status_code == 401
    assert client.get("/api/portafoglio/vendite").status_code == 401


def test_non_si_vende_l_acquisto_di_un_altro_utente(client, db):
    io = _utente(db, "io@example.com")
    posizione = _acquisto(db, _utente(db, "altro@example.com"))

    assert _registra(client, io, posizione).status_code == 404


def test_non_si_vendono_piu_copie_di_quelle_rimaste(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)  # 4 copie
    assert _registra(client, utente, posizione, quantita=3).status_code == 201

    risposta = _registra(client, utente, posizione, quantita=2)  # ne resta 1

    assert risposta.status_code == 409


def test_la_vendita_aggiorna_le_posizioni_aperte(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)
    _registra(client, utente, posizione, quantita=3)

    acquisti = client.get("/api/portafoglio/acquisti", headers=_intestazione(utente)).json()
    riepilogo = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()

    assert acquisti[0]["copie_vendute"] == 3
    assert riepilogo["n_copie"] == 1
    assert Decimal(riepilogo["costo_totale"]) == Decimal("12.00")  # 10 + 8 x 1/4


def test_vendere_tutto_toglie_la_posizione_dal_riepilogo(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)
    _registra(client, utente, posizione, quantita=4)

    riepilogo = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()

    assert riepilogo["n_posizioni"] == 0


@pytest.mark.parametrize(
    "campi",
    [
        {"quantita": 0},
        {"prezzo_unitario": "-1"},
        {"spese": "-0.01"},
        {"prezzo_unitario": "1.001"},
        {"data_vendita": "non-una-data"},
    ],
)
def test_rifiuta_valori_non_validi(client, db, campi):
    utente = _utente(db)
    posizione = _acquisto(db, utente)

    assert _registra(client, utente, posizione, **campi).status_code == 422


def test_elenco_con_totali_del_realizzato(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)
    _registra(client, utente, posizione)  # +13,00
    _registra(
        client, utente, posizione, prezzo_unitario="5.00", spese="0", data_vendita="2026-10-25"
    )

    dati = client.get("/api/portafoglio/vendite", headers=_intestazione(utente)).json()

    # Seconda vendita: ricavo 10, costo 24, profitto -14
    assert dati["n_vendite"] == 2 and dati["n_copie"] == 4
    assert Decimal(dati["ricavo"]) == Decimal("50.00")
    assert Decimal(dati["spese"]) == Decimal("3.00")
    assert Decimal(dati["costo"]) == Decimal("48.00")
    assert Decimal(dati["profitto_realizzato"]) == Decimal("-1.00")
    assert dati["vendite"][0]["data_vendita"] == "2026-10-25"  # la più recente per prima
    assert Decimal(dati["vendite"][0]["profitto"]) == Decimal("-14.00")


def test_elenco_vuoto(client, db):
    utente = _utente(db)

    dati = client.get("/api/portafoglio/vendite", headers=_intestazione(utente)).json()

    assert dati["n_vendite"] == 0 and dati["vendite"] == []
    assert dati["profitto_realizzato_percentuale"] is None


def test_elenco_solo_vendite_dell_utente(client, db):
    io = _utente(db, "io@example.com")
    altro = _utente(db, "altro@example.com")
    _registra(client, altro, _acquisto(db, altro))

    dati = client.get("/api/portafoglio/vendite", headers=_intestazione(io)).json()

    assert dati["n_vendite"] == 0


def test_annulla_una_vendita_riporta_le_copie(client, db):
    utente = _utente(db)
    posizione = _acquisto(db, utente)
    vendita = _registra(client, utente, posizione, quantita=4).json()

    risposta = client.delete(
        f"/api/portafoglio/vendite/{vendita['id']}", headers=_intestazione(utente)
    )

    assert risposta.status_code == 204
    riepilogo = client.get("/api/portafoglio/riepilogo", headers=_intestazione(utente)).json()
    assert riepilogo["n_copie"] == 4


def test_non_si_annulla_la_vendita_di_un_altro_utente(client, db):
    io = _utente(db, "io@example.com")
    altro = _utente(db, "altro@example.com")
    vendita = _registra(client, altro, _acquisto(db, altro)).json()

    risposta = client.delete(f"/api/portafoglio/vendite/{vendita['id']}", headers=_intestazione(io))

    assert risposta.status_code == 404


def test_l_elenco_si_puo_limitare_a_un_acquisto(client, db):
    utente = _utente(db)
    uno = _acquisto(db, utente)
    due = _acquisto(db, utente, quantita=2, costo_unitario=Decimal("3.00"), spese=Decimal("0"))
    _registra(client, utente, uno)
    _registra(client, utente, due, quantita=1, prezzo_unitario="5.00", spese="0")

    solo_uno = client.get(
        "/api/portafoglio/vendite", params={"acquisto_id": uno.id}, headers=_intestazione(utente)
    ).json()
    assert solo_uno["n_vendite"] == 1 and solo_uno["vendite"][0]["acquisto_id"] == uno.id
    assert Decimal(solo_uno["profitto_realizzato"]) == Decimal("13.00")

    tutte = client.get("/api/portafoglio/vendite", headers=_intestazione(utente)).json()
    assert tutte["n_vendite"] == 2


def test_il_filtro_per_acquisto_non_mostra_le_vendite_di_altri(client, db):
    mio, altro = _utente(db), _utente(db, "b@example.com")
    posizione_altro = _acquisto(db, altro)
    _registra(client, altro, posizione_altro)
    dati = client.get(
        "/api/portafoglio/vendite",
        params={"acquisto_id": posizione_altro.id},
        headers=_intestazione(mio),
    ).json()
    assert dati["n_vendite"] == 0 and dati["vendite"] == []


def test_la_vendita_dice_se_era_gradata_o_sigillata(client, db):
    utente = _utente(db)
    gradata = _acquisto(db, utente, condizione=None, societa_grading="PSA", voto=Decimal("9"))
    sigillata_carta = Carta(
        set_carte=db.query(Carta).one().set_carte, codice="", nome="Booster Box", tipo="box"
    )
    db.add(sigillata_carta)
    db.commit()
    sigillato = PosizionePortafoglio(
        utente_id=utente.id,
        carta_id=sigillata_carta.id,
        quantita=2,
        lingua="ja",
        costo_unitario=Decimal("60.00"),
        spese=Decimal("0"),
    )
    db.add(sigillato)
    db.commit()

    a = _registra(client, utente, gradata, quantita=1).json()
    b = _registra(client, utente, sigillato, quantita=1).json()

    assert (a["tipo"], a["grading"]) == ("carta", "PSA 9")
    assert (b["tipo"], b["grading"]) == ("box", None)
