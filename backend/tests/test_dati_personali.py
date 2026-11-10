"""Consenso alla registrazione, esportazione dei dati ed eliminazione dell'account (GDPR)."""

# Le fixture (db, client, chiave) sono quelle dei test di accesso: ruff le vede come ridefinite.
# ruff: noqa: F811

from decimal import Decimal

from sqlalchemy import select

from app.db.modelli import (
    Amicizia,
    DesiderioWishlist,
    Notifica,
    PosizionePortafoglio,
    Utente,
)
from app.legale import VERSIONE_TERMINI
from tests.test_accesso import chiave, client, db, intestazione, registra  # noqa: F401
from tests.test_amicizie import Persona
from tests.test_privacy_amici import _catalogo

# ---------- consenso ----------


def test_senza_consenso_niente_account(client, db):
    r = client.post(
        "/api/accesso/registrati",
        json={"email": "a@esempio.it", "password": "password-lunga", "nome": "Ada"},
    )
    assert r.status_code == 422 and "termini" in r.json()["detail"]
    r = client.post(
        "/api/accesso/registrati",
        json={"email": "a@esempio.it", "password": "password-lunga", "consenso": False},
    )
    assert r.status_code == 422
    assert db.scalar(select(Utente.id)) is None


def test_il_consenso_si_registra_con_data_e_versione(client, db):
    assert registra(client).status_code == 201
    utente = db.scalar(select(Utente))
    assert utente.termini_accettati_il is not None
    assert utente.versione_termini == VERSIONE_TERMINI


# ---------- esportazione ----------


def test_esportazione_ha_i_miei_dati_e_nessun_segreto(client, db):
    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    shanks, nami = _catalogo(db)
    ada.chiedi(bruno)
    db.add_all(
        [
            PosizionePortafoglio(
                utente_id=ada.id,
                carta_id=shanks.id,
                quantita=2,
                lingua="en",
                costo_unitario=Decimal("12.50"),
            ),
            DesiderioWishlist(utente_id=ada.id, carta_id=nami.id, prezzo_target=Decimal("9")),
            DesiderioWishlist(utente_id=bruno.id, carta_id=nami.id, note="segreto di bruno"),
        ]
    )
    db.commit()

    r = ada.chiama("GET", "/api/accesso/io/dati")
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"]
    dati = r.json()
    assert dati["profilo"]["email"] == "ada@esempio.it"
    assert dati["portafoglio"][0]["costo_unitario"] == "12.50"
    assert len(dati["wishlist"]) == 1
    assert dati["amici"] == [
        {
            "con": "bruno",
            "stato": "in_attesa",
            "richiesta_da_me": True,
            "creata_il": dati["amici"][0]["creata_il"],
        }
    ]
    # Niente segreti né dati di altri.
    testo = r.text
    assert "password_hash" not in testo and "versione_token" not in testo
    assert "segreto di bruno" not in testo and "bruno@esempio.it" not in testo


def test_esportazione_richiede_l_accesso(client):
    assert client.get("/api/accesso/io/dati").status_code == 401


# ---------- eliminazione ----------


def test_eliminazione_chiede_la_password(client, db):
    r = registra(client)
    h = intestazione(r.json()["token"])
    sbagliata = client.request("DELETE", "/api/accesso/io", headers=h, json={"password": "nope"})
    assert sbagliata.status_code == 403
    assert db.scalar(select(Utente.id)) is not None
    assert client.request("DELETE", "/api/accesso/io", headers=h).status_code == 422


def test_troppe_password_sbagliate_bloccano_l_eliminazione(client, db):
    h = intestazione(registra(client).json()["token"])
    for _ in range(5):
        r = client.request("DELETE", "/api/accesso/io", headers=h, json={"password": "x"})
        assert r.status_code == 403
    r = client.request("DELETE", "/api/accesso/io", headers=h, json={"password": "password-lunga"})
    assert r.status_code == 429
    assert db.scalar(select(Utente.id)) is not None


def test_eliminazione_cancella_tutto_di_me_e_niente_degli_altri(client, db):
    # Come in Postgres, le chiavi esterne con ON DELETE CASCADE devono fare il loro lavoro.
    db.connection().exec_driver_sql("PRAGMA foreign_keys=ON")

    ada, bruno = Persona(client, "ada"), Persona(client, "bruno")
    shanks, nami = _catalogo(db)
    ada.chiedi(bruno)
    db.add_all(
        [
            PosizionePortafoglio(
                utente_id=ada.id, carta_id=shanks.id, quantita=1, lingua="en", costo_unitario=1
            ),
            DesiderioWishlist(utente_id=ada.id, carta_id=nami.id),
            PosizionePortafoglio(
                utente_id=bruno.id, carta_id=shanks.id, quantita=1, lingua="en", costo_unitario=1
            ),
            Notifica(utente_id=ada.id, tipo="prova", titolo="t", testo="x"),
        ]
    )
    db.commit()

    r = ada.chiama("DELETE", "/api/accesso/io", json={"password": "password-lunga"})
    assert r.status_code == 204

    db.expire_all()
    assert db.scalar(select(Utente).where(Utente.id == ada.id)) is None
    for modello in (PosizionePortafoglio, DesiderioWishlist, Notifica, Amicizia):
        assert not [
            riga
            for riga in db.scalars(select(modello)).all()
            if getattr(riga, "utente_id", None) == ada.id
            or getattr(riga, "richiedente_id", None) == ada.id
        ], modello.__name__
    # Bruno è intatto, con la sua carta.
    assert db.scalar(select(Utente).where(Utente.id == bruno.id)) is not None
    assert len(db.scalars(select(PosizionePortafoglio)).all()) == 1
    # Il vecchio token non entra più.
    assert ada.chiama("GET", "/api/accesso/io").status_code == 401
