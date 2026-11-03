"""Notifiche push (Web Push) verso i dispositivi dell'utente.

Il browser, quando l'utente accetta le notifiche, dà un indirizzo del suo servizio push (Google
per Chrome e Android, Apple per Safari e iPhone, Mozilla per Firefox) e due chiavi. Il backend
manda lì il messaggio cifrato, firmato con la nostra chiave VAPID; il servizio lo consegna al
dispositivo anche ad app chiusa, e il service worker del sito (frontend/public/sw.js) lo mostra.

Senza VAPID_PRIVATE_KEY nel .env le push sono spente: gli avvisi restano nell'app e via email.
"""

import base64
import json
import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import Enum

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid
from pywebpush import WebPushException, webpush
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import chiave_privata_push, contatto_push
from app.db.modelli import IscrizionePush

log = logging.getLogger(__name__)

# Quanto il servizio push tiene il messaggio se il dispositivo è spento (secondi).
DURATA_MESSAGGIO = 24 * 3600


@dataclass
class MessaggioPush:
    titolo: str
    testo: str
    url: str = "/"
    # Notifiche con lo stesso tag si sostituiscono invece di accumularsi.
    tag: str | None = None


class EsitoPush(Enum):
    INVIATA = "inviata"
    SCADUTA = "scaduta"  # il dispositivo non è più iscritto: l'iscrizione va tolta
    ERRORE = "errore"


# Una funzione che consegna un messaggio a un dispositivo: i test ne passano una finta.
InviaPush = Callable[[IscrizionePush, MessaggioPush], EsitoPush]


def _b64url(dati: bytes) -> str:
    return base64.urlsafe_b64encode(dati).rstrip(b"=").decode()


def genera_chiavi() -> tuple[str, str]:
    """Una coppia nuova (privata, pubblica) in base64url, da mettere nel .env."""
    privata = ec.generate_private_key(ec.SECP256R1())
    numero = privata.private_numbers().private_value.to_bytes(32, "big")
    return _b64url(numero), _chiave_pubblica_di(_b64url(numero))


def _vapid(privata: str) -> Vapid:
    return Vapid.from_raw(privata.encode())


def _chiave_pubblica_di(privata: str) -> str:
    pubblica = _vapid(privata).public_key.public_bytes(
        Encoding.X962, PublicFormat.UncompressedPoint
    )
    return _b64url(pubblica)


def chiave_pubblica() -> str | None:
    """La chiave che il browser usa per iscriversi (applicationServerKey), o None se spente."""
    privata = chiave_privata_push()
    if privata is None:
        return None
    try:
        return _chiave_pubblica_di(privata)
    except Exception:
        log.error("VAPID_PRIVATE_KEY non valida: rigenerala con python -m scripts.chiavi_push")
        return None


def push_attive() -> bool:
    return chiave_pubblica() is not None


# Risposte (di Apple) che dicono che l'iscrizione non serve più: fatta con un'altra chiave
# VAPID o di un dispositivo non più registrato. Si toglie; il telefono si riiscrive da solo
# alla prossima apertura dell'app (frontend: sincronizzaPush in src/lib/notifiche.ts).
MOTIVI_ISCRIZIONE_NON_VALIDA = {
    "VapidPkHashMismatch",
    "BadDeviceToken",
    "DeviceTokenNotForTopic",
    "ExpiredSubscription",
    "Unregistered",
}


def _motivo(risposta) -> str | None:
    """Il motivo del rifiuto dato dal servizio push (Apple: {"reason": "BadJwtToken"})."""
    if risposta is None:
        return None
    try:
        dati = risposta.json()
    except Exception:
        testo = (getattr(risposta, "text", "") or "").strip()
        return testo[:120] or None
    if isinstance(dati, dict):
        motivo = dati.get("reason") or dati.get("message") or dati.get("error")
        return str(motivo)[:120] if motivo else None
    return None


def _servizio(endpoint: str) -> str:
    """Solo il nome del servizio (es. web.push.apple.com): l'endpoint intero è il dispositivo."""
    return endpoint.removeprefix("https://").split("/")[0]


def invia_push(iscrizione: IscrizionePush, messaggio: MessaggioPush) -> EsitoPush:
    privata = chiave_privata_push()
    if privata is None:
        return EsitoPush.ERRORE
    try:
        webpush(
            subscription_info={
                "endpoint": iscrizione.endpoint,
                "keys": {"p256dh": iscrizione.p256dh, "auth": iscrizione.auth},
            },
            data=json.dumps(asdict(messaggio)),
            vapid_private_key=_vapid(privata),
            vapid_claims={"sub": contatto_push()},
            ttl=DURATA_MESSAGGIO,
            timeout=10,
        )
    except WebPushException as errore:
        codice = errore.response.status_code if errore.response is not None else None
        motivo = _motivo(errore.response)
        if codice in (404, 410) or motivo in MOTIVI_ISCRIZIONE_NON_VALIDA:
            log.warning("Push: iscrizione non più valida (HTTP %s %s), la tolgo", codice, motivo)
            return EsitoPush.SCADUTA
        # Il messaggio di errore può contenere l'endpoint: bastano servizio, codice e motivo.
        log.warning(
            "Push rifiutata da %s (HTTP %s): %s",
            _servizio(iscrizione.endpoint),
            codice,
            motivo or "motivo non indicato",
        )
        return EsitoPush.ERRORE
    except Exception:
        log.exception("Invio push fallito")
        return EsitoPush.ERRORE
    return EsitoPush.INVIATA


def invia_a_utente(
    db: Session, utente_id: int, messaggio: MessaggioPush, invia: InviaPush = invia_push
) -> int:
    """Manda il messaggio a tutti i dispositivi dell'utente; toglie quelli non più iscritti.

    Restituisce a quanti dispositivi è partito. Il chiamante fa il commit.
    """
    inviate = 0
    for iscrizione in db.scalars(
        select(IscrizionePush).where(IscrizionePush.utente_id == utente_id)
    ).all():
        esito = invia(iscrizione, messaggio)
        if esito is EsitoPush.INVIATA:
            inviate += 1
        elif esito is EsitoPush.SCADUTA:
            db.delete(iscrizione)
    return inviate


def get_invia_push() -> InviaPush:
    """Dipendenza FastAPI: i test la sostituiscono con una funzione che non invia niente."""
    return invia_push
