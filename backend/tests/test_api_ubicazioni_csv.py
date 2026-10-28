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
    Gioco,
    PosizionePortafoglio,
    SetCarte,
    Ubicazione,
    Utente,
    Vendita,
)
from app.main import app
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
UBICAZIONI = "/api/portafoglio/ubicazioni"
IMPORT = "/api/portafoglio/import"
EXPORT = "/api/portafoglio/export.csv"
TESTATA = "carta_id;lingua;condizione;quantita;costo_unitario;spese;data_acquisto;ubicazione;note\n"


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


def _h(utente: Utente) -> dict[str, str]:
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


def _carta_id(db: Session) -> int:
    return db.query(Carta).one().id


def _importa(client, utente, testo: str, **parametri):
    return client.post(
        IMPORT,
        content=testo.encode("utf-8"),
        params=parametri,
        headers={**_h(utente), "Content-Type": "text/csv"},
    )


# ---- Ubicazioni ----


def test_ubicazioni_richiedono_l_accesso(client):
    assert client.get(UBICAZIONI).status_code == 401


def test_crea_ed_elenca(client, db):
    utente = _utente(db)

    creata = client.post(
        UBICAZIONI, json={"nome": " Cassaforte ", "tipo": "cassaforte"}, headers=_h(utente)
    )

    assert creata.status_code == 201
    assert creata.json()["nome"] == "Cassaforte"
    assert creata.json()["n_acquisti"] == 0
    assert [u["nome"] for u in client.get(UBICAZIONI, headers=_h(utente)).json()] == ["Cassaforte"]


def test_nome_doppio_e_tipo_sconosciuto(client, db):
    utente = _utente(db)
    client.post(UBICAZIONI, json={"nome": "Scatola 1", "tipo": "scatola"}, headers=_h(utente))

    doppio = client.post(UBICAZIONI, json={"nome": "Scatola 1"}, headers=_h(utente))
    tipo = client.post(UBICAZIONI, json={"nome": "Altra", "tipo": "frigo"}, headers=_h(utente))
    vuoto = client.post(UBICAZIONI, json={"nome": "   "}, headers=_h(utente))

    assert (doppio.status_code, tipo.status_code, vuoto.status_code) == (409, 422, 422)


def test_lo_stesso_nome_vale_per_utenti_diversi(client, db):
    uno, due = _utente(db, "uno@example.com"), _utente(db, "due@example.com")
    client.post(UBICAZIONI, json={"nome": "Cassaforte"}, headers=_h(uno))

    assert client.post(UBICAZIONI, json={"nome": "Cassaforte"}, headers=_h(due)).status_code == 201


def test_conta_acquisti_e_copie_rimaste(client, db):
    utente = _utente(db)
    ubicazione = Ubicazione(utente_id=utente.id, nome="Raccoglitore", tipo="raccoglitore")
    carta_id = _carta_id(db)
    posizione = PosizionePortafoglio(
        utente_id=utente.id,
        carta_id=carta_id,
        ubicazione=ubicazione,
        quantita=4,
        lingua="en",
        costo_unitario=Decimal("1"),
    )
    db.add_all([ubicazione, posizione])
    db.commit()
    db.add(
        Vendita(
            posizione_id=posizione.id,
            quantita=1,
            prezzo_unitario=Decimal("2"),
            data_vendita=date(2026, 10, 10),
        )
    )
    db.commit()

    voce = client.get(UBICAZIONI, headers=_h(utente)).json()[0]

    assert (voce["n_acquisti"], voce["n_copie"]) == (1, 3)


def test_modifica_e_non_modifica_quella_di_altri(client, db):
    io, altro = _utente(db, "io@example.com"), _utente(db, "altro@example.com")
    mia = client.post(UBICAZIONI, json={"nome": "Mia"}, headers=_h(io)).json()
    sua = client.post(UBICAZIONI, json={"nome": "Sua"}, headers=_h(altro)).json()

    ok = client.put(
        f"{UBICAZIONI}/{mia['id']}", json={"nome": "Mia 2", "tipo": "scatola"}, headers=_h(io)
    )
    no = client.put(f"{UBICAZIONI}/{sua['id']}", json={"nome": "Rubata"}, headers=_h(io))

    assert ok.status_code == 200 and ok.json()["nome"] == "Mia 2"
    assert no.status_code == 404


def test_rinomina_con_il_proprio_nome_non_e_un_conflitto(client, db):
    utente = _utente(db)
    creata = client.post(UBICAZIONI, json={"nome": "Mia"}, headers=_h(utente)).json()

    risposta = client.put(
        f"{UBICAZIONI}/{creata['id']}", json={"nome": "Mia", "tipo": "scatola"}, headers=_h(utente)
    )

    assert risposta.status_code == 200


def test_elimina_solo_se_vuota(client, db):
    utente = _utente(db)
    vuota = client.post(UBICAZIONI, json={"nome": "Vuota"}, headers=_h(utente)).json()
    piena = client.post(UBICAZIONI, json={"nome": "Piena"}, headers=_h(utente)).json()
    db.add(
        PosizionePortafoglio(
            utente_id=utente.id,
            carta_id=_carta_id(db),
            ubicazione_id=piena["id"],
            quantita=1,
            lingua="en",
            costo_unitario=Decimal("1"),
        )
    )
    db.commit()

    assert client.delete(f"{UBICAZIONI}/{vuota['id']}", headers=_h(utente)).status_code == 204
    assert client.delete(f"{UBICAZIONI}/{piena['id']}", headers=_h(utente)).status_code == 409


# ---- Importazione ----


def test_importa_acquisti_e_crea_le_ubicazioni_mancanti(client, db):
    utente = _utente(db)
    cid = _carta_id(db)
    testo = (
        TESTATA
        + f"{cid};en;NM;2;10,50;3;2026-10-01;Cassaforte;regalo\n"
        + f"{cid};ja;;1;4;;;cassaforte;\n"
    )

    risposta = _importa(client, utente, testo)

    assert risposta.status_code == 200
    assert risposta.json()["importati"] == 2
    assert risposta.json()["ubicazioni_create"] == ["Cassaforte"]
    acquisti = client.get("/api/portafoglio/acquisti", headers=_h(utente)).json()
    assert len(acquisti) == 2
    assert {a["ubicazione_id"] for a in acquisti} != {None}
    assert len({a["ubicazione_id"] for a in acquisti}) == 1  # «cassaforte» = «Cassaforte»
    assert db.query(Ubicazione).count() == 1


def test_riusa_l_ubicazione_esistente(client, db):
    utente = _utente(db)
    client.post(UBICAZIONI, json={"nome": "Cassaforte"}, headers=_h(utente))

    risposta = _importa(client, utente, TESTATA + f"{_carta_id(db)};en;NM;1;5;;;Cassaforte;\n")

    assert risposta.json()["ubicazioni_create"] == []
    assert db.query(Ubicazione).count() == 1


def test_trova_la_carta_dal_codice(client, db):
    utente = _utente(db)

    risposta = _importa(client, utente, "codice;lingua;quantita;costo_unitario\nop01-051;en;1;5\n")

    assert risposta.status_code == 200 and risposta.json()["importati"] == 1


def test_codice_con_piu_stampe_chiede_di_precisare(client, db):
    utente = _utente(db)
    kid = db.query(Carta).one()
    db.add(Carta(set_id=kid.set_id, codice="OP01-051", nome="Kid", versione="Alternate Art"))
    db.commit()
    testo = "codice;lingua;quantita;costo_unitario;versione\nOP01-051;en;1;5;\n"

    ambigua = _importa(client, utente, testo)
    precisa = _importa(client, utente, testo.replace("5;\n", "5;Alternate Art\n"))

    assert ambigua.status_code == 422
    assert "più stampe" in ambigua.json()["errori"][0]["messaggio"]
    assert precisa.status_code == 200 and precisa.json()["importati"] == 1


def test_tutto_o_niente_con_tutti_gli_errori(client, db):
    utente = _utente(db)
    cid = _carta_id(db)
    testo = (
        TESTATA
        + f"{cid};en;NM;1;5;;;;\n"  # buona
        + f"{cid};xx;NM;1;5;;;;\n"  # lingua sconosciuta
        + "999999;en;NM;1;5;;;;\n"  # carta inesistente
        + f"{cid};en;ZZ;1;5;;;;\n"  # condizione sconosciuta
        + f"{cid};en;NM;0;5;;;;\n"  # quantità zero
    )

    risposta = _importa(client, utente, testo)

    assert risposta.status_code == 422
    dati = risposta.json()
    assert dati["importati"] == 0
    assert [e["riga"] for e in dati["errori"]] == [3, 4, 5, 6]
    assert client.get("/api/portafoglio/acquisti", headers=_h(utente)).json() == []
    assert db.query(Ubicazione).count() == 0


def test_simulazione_non_salva(client, db):
    utente = _utente(db)

    risposta = _importa(
        client, utente, TESTATA + f"{_carta_id(db)};en;NM;1;5;;;Nuova;\n", simulazione="true"
    )

    assert risposta.status_code == 200
    assert risposta.json()["importati"] == 1 and risposta.json()["simulazione"] is True
    assert client.get("/api/portafoglio/acquisti", headers=_h(utente)).json() == []
    assert db.query(Ubicazione).count() == 0


def test_file_illeggibile_e_accesso(client, db):
    utente = _utente(db)

    assert _importa(client, utente, "").status_code == 422
    assert _importa(client, utente, "a;b\n1;2\n").status_code == 422
    assert client.post(IMPORT, content=b"x").status_code == 401


# ---- Esportazione ----


def test_esporta_e_riimporta(client, db):
    utente = _utente(db)
    cid = _carta_id(db)
    _importa(client, utente, TESTATA + f"{cid};en;NM;2;10,50;3;2026-10-01;Cassaforte;=prova\n")

    risposta = client.get(EXPORT, headers=_h(utente))

    assert risposta.status_code == 200
    assert risposta.headers["content-type"].startswith("text/csv")
    assert "attachment" in risposta.headers["content-disposition"]
    testo = risposta.content.decode("utf-8-sig")
    assert risposta.content.startswith(b"\xef\xbb\xbf")
    assert "OP01-051" in testo and "10,50" in testo and "Cassaforte" in testo
    assert "'=prova" in testo  # niente formule nel foglio di calcolo

    ancora = _importa(client, utente, testo)
    assert ancora.status_code == 200 and ancora.json()["importati"] == 1
    acquisti = client.get("/api/portafoglio/acquisti", headers=_h(utente)).json()
    assert len(acquisti) == 2 and {a["note"] for a in acquisti} == {"=prova"}


def test_esporta_solo_i_propri_acquisti(client, db):
    io, altro = _utente(db, "io@example.com"), _utente(db, "altro@example.com")
    _importa(client, altro, TESTATA + f"{_carta_id(db)};en;NM;1;5;;;;\n")

    testo = client.get(EXPORT, headers=_h(io)).content.decode("utf-8-sig")

    assert len(testo.strip().splitlines()) == 1  # solo l'intestazione


def test_esportazione_richiede_l_accesso(client):
    assert client.get(EXPORT).status_code == 401
