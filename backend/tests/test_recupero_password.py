import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import limite, posta
from app.api.carte import get_db
from app.db.modelli import Base, Utente
from app.limite import ContatoriInMemoria, get_contatori
from app.main import app
from app.posta import get_invia_reset
from app.sicurezza import (
    crea_token,
    crea_token_reset,
    leggi_token,
    leggi_token_reset,
    utente_dal_token,
)

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
PASSWORD = "password-lunga"
NUOVA = "nuova-password-ancora-piu-lunga"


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
        yield sessione


@pytest.fixture
def email_inviate():
    return []


@pytest.fixture
def contatori():
    return ContatoriInMemoria()


@pytest.fixture
def client(db, contatori, email_inviate):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_contatori] = lambda: contatori
    app.dependency_overrides[get_invia_reset] = lambda: lambda a, t: email_inviate.append((a, t))
    yield TestClient(app)
    app.dependency_overrides.clear()


def registra(client, email="mattia@esempio.it", password=PASSWORD):
    r = client.post(
        "/api/accesso/registrati", json={"email": email, "password": password, "consenso": True}
    )
    assert r.status_code == 201
    return r.json()["token"]


def accedi(client, email="mattia@esempio.it", password=PASSWORD):
    return client.post("/api/accesso/accedi", json={"email": email, "password": password})


def intestazione(token):
    return {"Authorization": f"Bearer {token}"}


# --- Uscire davvero ---------------------------------------------------------------------------


def test_esci_invalida_il_token_e_ogni_altro_gia_emesso(client):
    primo = registra(client)
    secondo = accedi(client).json()["token"]
    assert client.get("/api/accesso/io", headers=intestazione(primo)).status_code == 200

    assert client.post("/api/accesso/esci", headers=intestazione(primo)).status_code == 204

    assert client.get("/api/accesso/io", headers=intestazione(primo)).status_code == 401
    assert client.get("/api/accesso/io", headers=intestazione(secondo)).status_code == 401
    # Si può rientrare, con un token nuovo
    nuovo = accedi(client).json()["token"]
    assert client.get("/api/accesso/io", headers=intestazione(nuovo)).status_code == 200


def test_esci_richiede_di_essere_dentro(client):
    assert client.post("/api/accesso/esci").status_code == 401


def test_un_token_senza_versione_resta_valido_finche_la_versione_e_zero(client, db):
    # I token emessi prima dell'introduzione della versione non portano "v"
    import jwt

    token = registra(client)
    utente = db.query(Utente).one()
    vecchio = jwt.encode(
        {"sub": str(utente.id), "exp": datetime.now(UTC) + timedelta(days=1)},
        CHIAVE_DI_PROVA,
        algorithm="HS256",
    )
    assert client.get("/api/accesso/io", headers=intestazione(vecchio)).status_code == 200
    client.post("/api/accesso/esci", headers=intestazione(token))
    assert client.get("/api/accesso/io", headers=intestazione(vecchio)).status_code == 401


# --- Token di accesso e di reimpostazione non si scambiano -----------------------------------


def test_i_due_tipi_di_token_non_si_scambiano():
    accesso, reset = crea_token(7, versione=3), crea_token_reset(7, 3)
    assert leggi_token(accesso) == (7, 3) and utente_dal_token(accesso) == 7
    assert leggi_token_reset(reset) == (7, 3)
    assert leggi_token(reset) is None
    assert leggi_token_reset(accesso) is None


def test_il_token_di_reimpostazione_non_fa_entrare(client, db):
    registra(client)
    reset = crea_token_reset(db.query(Utente).one().id, 0)
    assert client.get("/api/accesso/io", headers=intestazione(reset)).status_code == 401


def test_un_token_di_accesso_non_reimposta_la_password(client):
    token = registra(client)
    r = client.post("/api/accesso/reimposta-password", json={"token": token, "password": NUOVA})
    assert r.status_code == 400
    assert accedi(client).status_code == 200  # la password è rimasta la stessa


# --- Recupero password ------------------------------------------------------------------------


def chiedi(client, email="mattia@esempio.it"):
    return client.post("/api/accesso/password-dimenticata", json={"email": email})


def test_il_recupero_manda_l_email_e_la_risposta_non_rivela_se_l_account_esiste(
    client, email_inviate
):
    registra(client)
    esiste = chiedi(client, "Mattia@Esempio.it")
    non_esiste = chiedi(client, "nessuno@esempio.it")
    assert esiste.status_code == non_esiste.status_code == 202
    assert esiste.json() == non_esiste.json()
    assert len(email_inviate) == 1
    destinatario, token = email_inviate[0]
    assert destinatario == "mattia@esempio.it"
    assert leggi_token_reset(token) is not None


def test_flusso_completo_di_reimpostazione(client, email_inviate):
    vecchio = registra(client)
    chiedi(client)
    token = email_inviate[0][1]

    r = client.post("/api/accesso/reimposta-password", json={"token": token, "password": NUOVA})
    assert r.status_code == 204

    assert accedi(client, password=NUOVA).status_code == 200
    assert accedi(client, password=PASSWORD).status_code == 401
    # Le sessioni aperte prima si chiudono: chi aveva rubato un token non entra più
    assert client.get("/api/accesso/io", headers=intestazione(vecchio)).status_code == 401


def test_il_link_si_usa_una_volta_sola(client, email_inviate):
    registra(client)
    chiedi(client)
    token = email_inviate[0][1]
    corpo = {"token": token, "password": NUOVA}
    assert client.post("/api/accesso/reimposta-password", json=corpo).status_code == 204
    secondo = client.post(
        "/api/accesso/reimposta-password", json={"token": token, "password": "un-altra-password-x"}
    )
    assert secondo.status_code == 400
    assert accedi(client, password=NUOVA).status_code == 200


def test_un_link_vecchio_non_vale_dopo_un_nuovo_accesso_con_cambio_password(client, email_inviate):
    registra(client)
    chiedi(client)
    primo = email_inviate[0][1]
    client.post("/api/accesso/reimposta-password", json={"token": primo, "password": NUOVA})
    chiedi(client)
    secondo = email_inviate[1][1]
    # Il secondo link è del dopo-cambio: vale; il primo no
    assert (
        client.post(
            "/api/accesso/reimposta-password", json={"token": primo, "password": NUOVA + "x"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/accesso/reimposta-password", json={"token": secondo, "password": NUOVA + "y"}
        ).status_code
        == 204
    )


def test_link_scaduto_o_manomesso(client, db):
    registra(client)
    utente_id = db.query(Utente).one().id
    scaduto = crea_token_reset(utente_id, 0, adesso=datetime.now(UTC) - timedelta(hours=2))
    for token in (scaduto, "non-e-un-token", crea_token_reset(utente_id, 0)[:-3] + "abc"):
        r = client.post("/api/accesso/reimposta-password", json={"token": token, "password": NUOVA})
        assert r.status_code == 400
        assert r.json()["detail"] == "Il link non è valido o è scaduto."
    assert accedi(client).status_code == 200


def test_la_nuova_password_deve_essere_valida(client, email_inviate):
    registra(client)
    chiedi(client)
    token = email_inviate[0][1]
    for password in ("corta", "x" * 100):
        r = client.post(
            "/api/accesso/reimposta-password", json={"token": token, "password": password}
        )
        assert r.status_code == 422
    # Il link non si è consumato con i tentativi non validi
    r = client.post("/api/accesso/reimposta-password", json={"token": token, "password": NUOVA})
    assert r.status_code == 204


def test_un_account_disattivato_non_recupera_la_password(client, db, email_inviate):
    registra(client)
    db.query(Utente).one().attivo = False
    db.commit()
    assert chiedi(client).status_code == 202
    assert email_inviate == []


def test_il_recupero_e_limitato_per_email_senza_rivelarlo(client, email_inviate):
    registra(client)
    risposte = [chiedi(client).status_code for _ in range(5)]
    assert risposte == [202] * 5  # la risposta non cambia...
    assert len(email_inviate) == 3  # ...ma dopo la terza l'email non parte più


def test_il_recupero_e_limitato_per_ip(client):
    for _ in range(10):
        assert chiedi(client, "a@esempio.it").status_code == 202
    r = chiedi(client, "b@esempio.it")
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0


# --- Limite ai tentativi di accesso ------------------------------------------------------------


def test_dopo_cinque_password_sbagliate_si_aspetta(client):
    registra(client)
    for _ in range(5):
        assert accedi(client, password="sbagliata-sbagliata").status_code == 401
    bloccato = accedi(client)  # anche con la password giusta
    assert bloccato.status_code == 429
    assert "Troppi tentativi" in bloccato.json()["detail"]
    assert int(bloccato.headers["Retry-After"]) > 0


def test_un_accesso_riuscito_azzera_i_tentativi_sbagliati(client):
    registra(client)
    for _ in range(3):
        accedi(client, password="sbagliata-sbagliata")
    assert accedi(client).status_code == 200
    for _ in range(4):
        assert accedi(client, password="sbagliata-sbagliata").status_code == 401
    assert accedi(client).status_code == 200


def test_il_blocco_di_un_ip_non_chiude_fuori_chi_arriva_da_un_altro(client, db, contatori):
    registra(client)
    for _ in range(5):
        accedi(client, password="sbagliata-sbagliata")
    assert accedi(client).status_code == 429
    altro = TestClient(app, client=("203.0.113.9", 50000))
    r = altro.post("/api/accesso/accedi", json={"email": "mattia@esempio.it", "password": PASSWORD})
    assert r.status_code == 200


def test_email_inesistente_conta_come_una_sbagliata_e_non_si_distingue(client):
    for _ in range(5):
        assert accedi(client, "fantasma@esempio.it").status_code == 401
    assert accedi(client, "fantasma@esempio.it").status_code == 429


def test_lo_stesso_ip_che_prova_molte_email_viene_fermato(client):
    for i in range(30):
        assert accedi(client, f"utente{i}@esempio.it").status_code == 401
    assert accedi(client, "altro@esempio.it").status_code == 429


# --- Contatori e posta -------------------------------------------------------------------------


def test_i_contatori_in_memoria_scadono(monkeypatch):
    contatori = ContatoriInMemoria()
    ora = [1000.0]
    monkeypatch.setattr(limite.time, "monotonic", lambda: ora[0])
    contatori.aggiungi("k", 60)
    ora[0] += 30
    contatori.aggiungi("k", 60)
    assert contatori.conta("k") == (2, 31)  # la finestra parte dal primo e non si allunga
    ora[0] += 31
    assert contatori.conta("k") == (0, 0)
    contatori.aggiungi("k", 60)
    contatori.azzera("k")
    assert contatori.conta("k") == (0, 0)


def test_il_link_porta_il_token_nel_frammento_e_non_nella_query(monkeypatch):
    monkeypatch.setenv("APP_URL", "https://carte.example/")
    link = posta.link_reimpostazione("abc.def")
    assert link == "https://carte.example/reimposta-password#token=abc.def"
    assert "?" not in link


def test_senza_smtp_in_sviluppo_il_link_va_nel_log(monkeypatch, caplog):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "development")
    with caplog.at_level(logging.WARNING, logger="app.posta"):
        posta.invia_reset_password("a@esempio.it", "tok123")
    assert "reimposta-password#token=tok123" in caplog.text


def test_senza_smtp_in_produzione_il_link_non_va_nel_log(monkeypatch, caplog):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "production")
    with caplog.at_level(logging.WARNING, logger="app.posta"):
        posta.invia_reset_password("a@esempio.it", "tok123")
    assert "tok123" not in caplog.text
    assert "SMTP_HOST" in caplog.text


def test_con_smtp_l_email_parte_con_il_link(monkeypatch):
    inviati = []

    class ServerFinto:
        def __init__(self, host, porta, timeout):
            inviati.append(("connessione", host, porta))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            inviati.append("tls")

        def login(self, utente, password):
            inviati.append(("login", utente))

        def send_message(self, messaggio):
            inviati.append(messaggio)

    monkeypatch.setenv("SMTP_HOST", "smtp.esempio.it")
    monkeypatch.setenv("SMTP_USER", "utente")
    monkeypatch.setenv("SMTP_FROM", "carte@esempio.it")
    monkeypatch.setattr(posta.smtplib, "SMTP", ServerFinto)
    posta.invia_reset_password("a@esempio.it", "tok123")
    assert inviati[:3] == [("connessione", "smtp.esempio.it", 587), "tls", ("login", "utente")]
    messaggio = inviati[3]
    assert messaggio["To"] == "a@esempio.it" and messaggio["From"] == "carte@esempio.it"
    assert "reimposta-password#token=tok123" in messaggio.get_content()


def test_se_l_invio_fallisce_non_si_rompe_e_il_token_non_va_nel_log(monkeypatch, caplog):
    def esplode(*args, **kwargs):
        raise OSError("rete assente")

    monkeypatch.setenv("SMTP_HOST", "smtp.esempio.it")
    monkeypatch.setattr(posta.smtplib, "SMTP", esplode)
    with caplog.at_level(logging.WARNING, logger="app.posta"):
        posta.invia_reset_password("a@esempio.it", "tok-segreto")
    assert "tok-segreto" not in caplog.text
