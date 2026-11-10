"""Invio delle push: il contatto nel token VAPID e cosa si fa con le risposte del servizio.

Apple (web.push.apple.com) è il più severo: rifiuta con 403 BadJwtToken un contatto che non è
un mailto o un https valido, e con 403 VapidPkHashMismatch le iscrizioni fatte con un'altra
chiave. Nessuna push parte davvero: `webpush` è sostituito.
"""

import logging

import pytest
from pywebpush import WebPushException

from app.config import contatto_push
from app.db.modelli import IscrizionePush
from app.notifiche import push
from app.notifiche.push import EsitoPush, MessaggioPush, genera_chiavi, invia_push

# ---------- contatto (campo "sub" del token VAPID) ----------


@pytest.fixture
def ambiente(monkeypatch):
    for nome in ("VAPID_SUBJECT", "SMTP_FROM", "APP_URL"):
        monkeypatch.delenv(nome, raising=False)

    def imposta(**valori):
        for nome, valore in valori.items():
            monkeypatch.setenv(nome, valore)

    return imposta


@pytest.mark.parametrize(
    ("valore", "atteso"),
    [
        ("mailto:avvisi@dokidoki.it", "mailto:avvisi@dokidoki.it"),
        ("avvisi@dokidoki.it", "mailto:avvisi@dokidoki.it"),
        ("mailto: avvisi@dokidoki.it", "mailto:avvisi@dokidoki.it"),
        ("Doki Doki <avvisi@dokidoki.it>", "mailto:avvisi@dokidoki.it"),
        ("  https://dokidoki.vercel.app/  ", "https://dokidoki.vercel.app"),
    ],
)
def test_il_contatto_viene_ripulito(ambiente, valore, atteso):
    ambiente(VAPID_SUBJECT=valore)
    assert contatto_push() == atteso


@pytest.mark.parametrize(
    "valore",
    ["mailto:avvisi@example.com", "https://localhost:3000", "http://dokidoki.it", "niente", ""],
)
def test_un_contatto_che_apple_rifiuterebbe_lascia_il_posto_al_successivo(ambiente, valore):
    ambiente(VAPID_SUBJECT=valore, SMTP_FROM="Doki Doki <avvisi@dokidoki.it>")
    assert contatto_push() == "mailto:avvisi@dokidoki.it"


def test_senza_email_vale_l_indirizzo_del_sito(ambiente):
    ambiente(APP_URL="https://dokidoki.vercel.app")
    assert contatto_push() == "https://dokidoki.vercel.app"


def test_mai_un_contatto_finto(ambiente):
    ambiente(APP_URL="http://localhost:3000")
    contatto = contatto_push()
    assert contatto.startswith("https://") and "localhost" not in contatto


# ---------- risposte del servizio push ----------


class Risposta:
    def __init__(self, codice, corpo=None):
        self.status_code = codice
        self._corpo = corpo
        self.text = "" if corpo is None else str(corpo)

    def json(self):
        if self._corpo is None:
            raise ValueError("vuota")
        return self._corpo


@pytest.fixture
def iscrizione(monkeypatch):
    privata, _ = genera_chiavi()
    monkeypatch.setenv("VAPID_PRIVATE_KEY", privata)
    monkeypatch.setenv("VAPID_SUBJECT", "mailto:avvisi@dokidoki.it")
    return IscrizionePush(
        utente_id=1,
        endpoint="https://web.push.apple.com/QSegreto-del-dispositivo",
        p256dh="k",
        auth="a",
    )


def _risponde(monkeypatch, risposta):
    chiamate = []

    def finto_webpush(**kwargs):
        chiamate.append(kwargs)
        if risposta is not None:
            raise WebPushException("rifiutata", response=risposta)

    monkeypatch.setattr(push, "webpush", finto_webpush)
    return chiamate


def test_invio_riuscito_con_contatto_valido(monkeypatch, iscrizione):
    chiamate = _risponde(monkeypatch, None)
    assert invia_push(iscrizione, MessaggioPush("Ciao", "prova")) is EsitoPush.INVIATA
    assert chiamate[0]["vapid_claims"]["sub"] == "mailto:avvisi@dokidoki.it"


@pytest.mark.parametrize(
    "risposta",
    [
        Risposta(410),
        Risposta(404),
        Risposta(403, {"reason": "VapidPkHashMismatch"}),
        Risposta(400, {"reason": "BadDeviceToken"}),
    ],
)
def test_iscrizione_non_piu_valida_va_tolta(monkeypatch, iscrizione, risposta):
    _risponde(monkeypatch, risposta)
    assert invia_push(iscrizione, MessaggioPush("Ciao", "prova")) is EsitoPush.SCADUTA


def test_rifiuto_nel_log_con_il_motivo_ma_senza_l_endpoint(monkeypatch, iscrizione, caplog):
    _risponde(monkeypatch, Risposta(403, {"reason": "BadJwtToken"}))
    with caplog.at_level(logging.WARNING, logger="app.notifiche.push"):
        assert invia_push(iscrizione, MessaggioPush("Ciao", "prova")) is EsitoPush.ERRORE
    assert "web.push.apple.com" in caplog.text and "403" in caplog.text
    assert "BadJwtToken" in caplog.text
    assert "QSegreto" not in caplog.text
