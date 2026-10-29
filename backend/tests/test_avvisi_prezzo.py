from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.carte import get_db
from app.db.modelli import (
    Base,
    Carta,
    DesiderioWishlist,
    Gioco,
    IscrizionePush,
    Notifica,
    PreferenzeNotifiche,
    PrezzoGiornaliero,
    SetCarte,
    Utente,
)
from app.main import app
from app.notifiche.avvisi import controlla_soglie, euro
from app.notifiche.push import EsitoPush, genera_chiavi, get_invia_push
from app.sicurezza import crea_token

CHIAVE_DI_PROVA = "chiave-di-prova-lunga-almeno-trentadue-caratteri-0123456789"
OGGI = date(2026, 10, 27)


@pytest.fixture(autouse=True)
def chiave(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", CHIAVE_DI_PROVA)
    monkeypatch.delenv("VAPID_PRIVATE_KEY", raising=False)


class PushFinte:
    """Registra i messaggi invece di mandarli; gli endpoint in `scaduti` risultano disiscritti."""

    def __init__(self, scaduti=()):
        self.inviate: list[tuple[str, str]] = []
        self.scaduti = set(scaduti)

    def __call__(self, iscrizione, messaggio):
        if iscrizione.endpoint in self.scaduti:
            return EsitoPush.SCADUTA
        self.inviate.append((iscrizione.endpoint, messaggio.titolo))
        return EsitoPush.INVIATA


class EmailFinte:
    def __init__(self):
        self.inviate: list[tuple[str, str, str]] = []

    def __call__(self, destinatario, oggetto, testo):
        self.inviate.append((destinatario, oggetto, testo))
        return True


def prezzo(carta, mediana, lingua="en", giorno=OGGI):
    return PrezzoGiornaliero(
        carta=carta,
        data=giorno,
        lingua=lingua,
        condizione="NM",
        condizione_originale="Near Mint",
        fonte="cardtrader",
        n_offerte=10,
        prezzo_min=Decimal("0.10"),
        prezzo_mediana=Decimal(mediana),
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
        shanks = Carta(set_carte=op01, codice="OP01-120", nome="Shanks", rarita="Secret Rare")
        sessione.add_all([gioco, op01, shanks, prezzo(shanks, "10.00")])
        sessione.commit()
        yield sessione


def _utente(db, email="a@example.com"):
    utente = Utente(email=email)
    db.add(utente)
    db.commit()
    return utente


def _shanks(db):
    return db.scalar(select(Carta))


def _desiderio(db, utente, target, lingua="en"):
    voce = DesiderioWishlist(
        utente_id=utente.id, carta_id=_shanks(db).id, lingua=lingua, prezzo_target=Decimal(target)
    )
    db.add(voce)
    db.commit()
    return voce


def _iscrivi(db, utente, endpoint="https://push.example.com/1"):
    db.add(IscrizionePush(utente_id=utente.id, endpoint=endpoint, p256dh="k", auth="a"))
    db.commit()


def _nuovo_prezzo(db, mediana):
    """Il prezzo di domani, così diventa il più recente."""
    db.add(prezzo(_shanks(db), mediana, giorno=date(2026, 10, 28)))
    db.commit()


def test_avvisa_quando_scende_sotto_il_target(db):
    utente = _utente(db)
    _desiderio(db, utente, "12.00")
    _iscrivi(db, utente)
    push = PushFinte()

    esito = controlla_soglie(db, invia=push, invia_mail=EmailFinte())

    assert esito.avvisi == 1
    assert push.inviate == [("https://push.example.com/1", "Shanks è sotto il tuo prezzo")]
    notifica = db.scalar(select(Notifica))
    assert notifica.url == f"/carta/{_shanks(db).id}"
    assert "10,00 €" in notifica.testo and "12,00 €" in notifica.testo
    assert "Inglese" in notifica.testo


def test_sopra_il_target_e_senza_target_non_avvisa(db):
    utente = _utente(db)
    _desiderio(db, utente, "9.00")
    db.add(DesiderioWishlist(utente_id=utente.id, carta_id=_shanks(db).id, lingua="ja"))
    db.commit()

    assert controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte()).avvisi == 0
    assert db.scalar(select(Notifica)) is None


def test_non_ripete_lo_stesso_avviso(db):
    utente = _utente(db)
    _desiderio(db, utente, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())
    _nuovo_prezzo(db, "9.50")  # scende un po', ma meno del 10%

    assert controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte()).avvisi == 0


def test_avvisa_di_nuovo_se_scende_ancora_del_10_percento(db):
    utente = _utente(db)
    _desiderio(db, utente, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())
    _nuovo_prezzo(db, "8.90")
    push = PushFinte()
    _iscrivi(db, utente)

    assert controlla_soglie(db, invia=push, invia_mail=EmailFinte()).avvisi == 1
    assert push.inviate[0][1] == "Shanks è sceso ancora"


def test_nuovi_ribassi_spenti(db):
    utente = _utente(db)
    db.add(PreferenzeNotifiche(utente_id=utente.id, nuovi_ribassi=False))
    _desiderio(db, utente, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())
    _nuovo_prezzo(db, "5.00")

    assert controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte()).avvisi == 0


def test_tornata_sopra_il_target_avvisa_di_nuovo_alla_prossima_discesa(db):
    utente = _utente(db)
    voce = _desiderio(db, utente, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())
    _nuovo_prezzo(db, "15.00")

    esito = controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())
    assert esito.riarmate == 1
    assert voce.avvisato_il is None

    db.add(prezzo(_shanks(db), "11.00", giorno=date(2026, 10, 29)))
    db.commit()
    assert controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte()).avvisi == 1


def test_avvisi_spenti_non_avvisa_ma_resta_pronto(db):
    utente = _utente(db)
    db.add(PreferenzeNotifiche(utente_id=utente.id, avvisi_prezzo=False))
    voce = _desiderio(db, utente, "12.00")

    assert controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte()).avvisi == 0
    assert voce.avvisato_il is None  # riaccendendo gli avvisi arriva


def test_canali_push_ed_email_secondo_le_preferenze(db):
    utente = _utente(db)
    db.add(PreferenzeNotifiche(utente_id=utente.id, push=False, email=True))
    _desiderio(db, utente, "12.00")
    _iscrivi(db, utente)
    push, email = PushFinte(), EmailFinte()

    esito = controlla_soglie(db, invia=push, invia_mail=email)

    assert push.inviate == []
    assert esito.email == 1
    destinatario, oggetto, testo = email.inviate[0]
    assert destinatario == "a@example.com"
    assert oggetto == "Shanks è sotto il tuo prezzo"
    assert "/carta/" in testo


def test_toglie_i_dispositivi_non_piu_iscritti(db):
    utente = _utente(db)
    _desiderio(db, utente, "12.00")
    _iscrivi(db, utente, "https://push.example.com/vecchio")
    _iscrivi(db, utente, "https://push.example.com/nuovo")
    push = PushFinte(scaduti={"https://push.example.com/vecchio"})

    controlla_soglie(db, invia=push, invia_mail=EmailFinte())

    assert [e for e, _ in push.inviate] == ["https://push.example.com/nuovo"]
    assert [i.endpoint for i in db.scalars(select(IscrizionePush))] == [
        "https://push.example.com/nuovo"
    ]


def test_tanti_avvisi_una_sola_push_di_riepilogo(db):
    utente = _utente(db)
    op01 = db.scalar(select(SetCarte))
    for i in range(4):
        carta = Carta(set_carte=op01, codice=f"OP01-00{i}", nome=f"Carta {i}")
        db.add_all([carta, prezzo(carta, "1.00")])
        db.flush()
        db.add(DesiderioWishlist(utente_id=utente.id, carta_id=carta.id, prezzo_target=2))
    db.commit()
    _iscrivi(db, utente)
    push = PushFinte()

    esito = controlla_soglie(db, invia=push, invia_mail=EmailFinte())

    assert esito.avvisi == 4
    assert push.inviate == [("https://push.example.com/1", "4 carte sotto il tuo prezzo")]
    assert len(db.scalars(select(Notifica)).all()) == 4  # nell'app una per carta


def test_cambiare_il_target_riarma_l_avviso(db):
    utente = _utente(db)
    voce = _desiderio(db, utente, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())
    assert voce.avvisato_il is not None

    app.dependency_overrides[get_db] = lambda: db
    try:
        r = TestClient(app).put(
            f"/api/wishlist/{voce.id}",
            json={"carta_id": voce.carta_id, "lingua": "en", "prezzo_target": "11"},
            headers=_h(utente),
        )
    finally:
        app.dependency_overrides.clear()
    assert r.status_code == 200
    db.refresh(voce)
    assert voce.avvisato_il is None


def test_euro_all_italiana():
    assert euro(Decimal("1234.5")) == "1.234,50 €"


def test_chiavi_generate_valide(monkeypatch):
    from app.notifiche.push import chiave_pubblica

    privata, pubblica = genera_chiavi()
    monkeypatch.setenv("VAPID_PRIVATE_KEY", privata)
    assert chiave_pubblica() == pubblica
    assert len(pubblica) == 87  # 65 byte in base64url, il formato che vuole il browser


# --- API ---


def _h(utente):
    return {"Authorization": f"Bearer {crea_token(utente.id)}"}


@pytest.fixture
def client(db):
    push = PushFinte()
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_invia_push] = lambda: push
    c = TestClient(app)
    c.push = push
    yield c
    app.dependency_overrides.clear()


ISCRIZIONE = {
    "endpoint": "https://fcm.googleapis.com/fcm/send/abc",
    "keys": {"p256dh": "BPk", "auth": "xyz"},
    "dispositivo": "Chrome su Android",
}


def test_campanella_e_segna_lette(client, db):
    utente = _utente(db)
    _desiderio(db, utente, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())

    dati = client.get("/api/notifiche", headers=_h(utente)).json()
    assert dati["n_non_lette"] == 1
    assert dati["notifiche"][0]["titolo"] == "Shanks è sotto il tuo prezzo"
    assert dati["notifiche"][0]["letta"] is False

    assert client.post("/api/notifiche/lette", headers=_h(utente)).status_code == 204
    assert client.get("/api/notifiche", headers=_h(utente)).json()["n_non_lette"] == 0


def test_preferenze_predefinite_e_salvate(client, db):
    utente = _utente(db)
    stato = client.get("/api/notifiche/preferenze", headers=_h(utente)).json()
    assert stato == {
        "avvisi_prezzo": True,
        "nuovi_ribassi": True,
        "push": True,
        "email": False,
        "amicizie": True,
        "scambi": True,
        "doppioni_amici": True,
        "push_disponibili": False,  # nessuna VAPID_PRIVATE_KEY nei test
        "n_dispositivi": 0,
    }
    nuove = {
        "avvisi_prezzo": True,
        "nuovi_ribassi": False,
        "push": True,
        "email": True,
        "amicizie": True,
        "scambi": False,
        "doppioni_amici": True,
    }
    salvato = client.put("/api/notifiche/preferenze", json=nuove, headers=_h(utente)).json()
    assert salvato["email"] is True and salvato["nuovi_ribassi"] is False
    assert salvato["scambi"] is False and salvato["amicizie"] is True


def test_iscrizione_dispositivo_e_prova(client, db):
    utente = _utente(db)
    r = client.post("/api/notifiche/push/iscrizioni", json=ISCRIZIONE, headers=_h(utente))
    assert r.status_code == 201
    assert r.json()["n_dispositivi"] == 1
    # Lo stesso browser che si iscrive di nuovo non crea un doppione
    client.post("/api/notifiche/push/iscrizioni", json=ISCRIZIONE, headers=_h(utente))
    assert len(db.scalars(select(IscrizionePush)).all()) == 1

    prova = client.post("/api/notifiche/prova", headers=_h(utente)).json()
    assert prova == {"inviate": 1}
    assert client.push.inviate == [(ISCRIZIONE["endpoint"], "Notifiche attive")]

    client.post(
        "/api/notifiche/push/disiscrivi",
        json={"endpoint": ISCRIZIONE["endpoint"]},
        headers=_h(utente),
    )
    assert db.scalar(select(IscrizionePush)) is None


def test_dispositivo_che_cambia_account(client, db):
    mario, luigi = _utente(db, "mario@example.com"), _utente(db, "luigi@example.com")
    client.post("/api/notifiche/push/iscrizioni", json=ISCRIZIONE, headers=_h(mario))
    client.post("/api/notifiche/push/iscrizioni", json=ISCRIZIONE, headers=_h(luigi))
    assert db.scalar(select(IscrizionePush)).utente_id == luigi.id


def test_rifiuta_endpoint_non_https_e_senza_accesso(client, db):
    utente = _utente(db)
    finto = {**ISCRIZIONE, "endpoint": "http://localhost:6379/"}
    r = client.post("/api/notifiche/push/iscrizioni", json=finto, headers=_h(utente))
    assert r.status_code == 422
    assert client.get("/api/notifiche").status_code == 401


def test_ognuno_vede_solo_le_sue_notifiche(client, db):
    mario, luigi = _utente(db, "mario@example.com"), _utente(db, "luigi@example.com")
    _desiderio(db, mario, "12.00")
    controlla_soglie(db, invia=PushFinte(), invia_mail=EmailFinte())

    assert client.get("/api/notifiche", headers=_h(luigi)).json()["notifiche"] == []
    client.post("/api/notifiche/lette", headers=_h(luigi))
    assert client.get("/api/notifiche", headers=_h(mario)).json()["n_non_lette"] == 1
