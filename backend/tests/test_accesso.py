from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import Base, Gioco, Utente
from app.limite import ContatoriInMemoria, get_contatori
from app.main import app
from app.sicurezza import DURATA_TOKEN, crea_token, utente_dal_token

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
        sessione.add(Gioco(codice="onepiece", nome="One Piece", cardtrader_id=15))
        sessione.commit()
        yield sessione


@pytest.fixture
def client(db):
    contatori = ContatoriInMemoria()  # mai il Redis vero: i tentativi non si accumulano tra i test
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_contatori] = lambda: contatori
    yield TestClient(app)
    app.dependency_overrides.clear()


def registra(client, email="Mattia@Esempio.it", password="password-lunga", nome="Mattia"):
    return client.post(
        "/api/accesso/registrati",
        json={"email": email, "password": password, "nome": nome, "consenso": True},
    )


def intestazione(token):
    return {"Authorization": f"Bearer {token}"}


def test_registrazione_crea_utente_privato_con_password_cifrata(client, db):
    r = registra(client)
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["utente"]["email"] == "mattia@esempio.it"  # salvata in minuscolo
    assert corpo["utente"]["onboarding_completato"] is False
    assert corpo["utente"]["privacy"] == {
        "valore_totale": "io",
        "portafoglio": "io",
        "acquisti": "io",
        "wishlist": "io",
        "doppioni": "io",
        "attivita": "io",
    }
    utente = db.query(Utente).one()
    assert utente.password_hash and "password-lunga" not in utente.password_hash


def test_email_gia_usata(client):
    registra(client)
    r = registra(client, email="mattia@esempio.it")
    assert r.status_code == 409


@pytest.mark.parametrize(
    "email,password",
    [("non-una-email", "password-lunga"), ("a@b.it", "corta"), ("a@b.it", "x" * 73)],
)
def test_dati_di_registrazione_non_validi(client, email, password):
    assert registra(client, email=email, password=password).status_code == 422


def test_accesso_con_password_giusta_e_sbagliata(client):
    registra(client)
    giusto = client.post(
        "/api/accesso/accedi", json={"email": " MATTIA@esempio.it ", "password": "password-lunga"}
    )
    assert giusto.status_code == 200
    assert giusto.json()["utente"]["nome"] == "Mattia"

    sbagliata = client.post(
        "/api/accesso/accedi", json={"email": "mattia@esempio.it", "password": "un'altra"}
    )
    sconosciuta = client.post(
        "/api/accesso/accedi", json={"email": "nessuno@esempio.it", "password": "password-lunga"}
    )
    # Stesso errore: non si scopre se l'email esiste.
    assert sbagliata.status_code == sconosciuta.status_code == 401
    assert sbagliata.json() == sconosciuta.json()


def test_profilo_richiede_un_token_valido(client):
    token = registra(client).json()["token"]
    assert client.get("/api/accesso/io", headers=intestazione(token)).status_code == 200
    assert client.get("/api/accesso/io").status_code == 401
    assert client.get("/api/accesso/io", headers=intestazione("manomesso")).status_code == 401
    assert client.get("/api/accesso/io", headers={"Authorization": token}).status_code == 401


def test_token_scaduto(client):
    utente_id = registra(client).json()["utente"]["id"]
    vecchio = crea_token(utente_id, adesso=datetime.now(UTC) - DURATA_TOKEN - timedelta(minutes=1))
    assert utente_dal_token(vecchio) is None
    assert client.get("/api/accesso/io", headers=intestazione(vecchio)).status_code == 401


def test_primo_avvio_salva_scelte_e_privacy(client):
    token = registra(client).json()["token"]
    r = client.put(
        "/api/accesso/io/primo-avvio",
        headers=intestazione(token),
        json={
            "giochi": ["onepiece"],
            "lingue": ["it", "ja", "it"],
            "privacy": {"valore_totale": "amici"},
        },
    )
    assert r.status_code == 200
    profilo = r.json()
    assert profilo["onboarding_completato"] is True
    assert profilo["giochi"] == ["onepiece"]
    assert profilo["lingue"] == ["it", "ja"]
    assert profilo["privacy"]["valore_totale"] == "amici"
    assert profilo["privacy"]["acquisti"] == "io"


@pytest.mark.parametrize(
    "dati",
    [{"giochi": []}, {"giochi": ["magic"]}, {"giochi": ["onepiece"], "lingue": ["klingon"]}],
)
def test_primo_avvio_rifiuta_scelte_non_valide(client, dati):
    token = registra(client).json()["token"]
    r = client.put("/api/accesso/io/primo-avvio", headers=intestazione(token), json=dati)
    assert r.status_code == 422


def test_senza_chiave_segreta_vera_non_si_firmano_token(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "change_me_to_a_long_random_string")
    with pytest.raises(RuntimeError):
        crea_token(1)
