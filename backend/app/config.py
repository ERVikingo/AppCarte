"""Configurazione letta dall'ambiente (file .env nella radice del progetto)."""

import os
import re
from pathlib import Path

from dotenv import load_dotenv

RADICE_PROGETTO = Path(__file__).resolve().parents[2]

# Le variabili già presenti nell'ambiente hanno la precedenza sul file .env.
load_dotenv(RADICE_PROGETTO / ".env", override=False)


def url_database() -> str:
    """URL del database, con il driver psycopg 3 che usiamo."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL non è impostato. Copia .env.example in .env nella radice del progetto."
        )
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def token_cardtrader() -> str:
    """Token API di CardTrader. Non viene mai stampato né registrato nei log."""
    token = os.environ.get("CARDTRADER_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "CARDTRADER_TOKEN non è impostato. Copia .env.example in .env nella radice "
            "del progetto e inserisci il tuo token CardTrader."
        )
    return token


# Valori d'esempio di .env.example: firmare i token con questi vorrebbe dire firmarli con una
# chiave che chiunque conosce.
_CHIAVI_DI_ESEMPIO = ("change_me", "your_")


def chiave_segreta() -> str:
    """Chiave con cui si firmano i token di accesso. Non viene mai stampata né registrata."""
    chiave = os.environ.get("SECRET_KEY", "").strip()
    if not chiave or chiave.startswith(_CHIAVI_DI_ESEMPIO) or len(chiave) < 32:
        raise RuntimeError(
            "SECRET_KEY manca o è quella d'esempio. Mettine una lunga e casuale nel file .env, "
            'per esempio con: python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    return chiave


def url_app() -> str:
    """Indirizzo del sito (frontend), per i link nelle email."""
    return os.environ.get("APP_URL", "http://localhost:3000").strip().rstrip("/")


def in_sviluppo() -> bool:
    return os.environ.get("ENVIRONMENT", "development").strip().lower() == "development"


def chiave_privata_push() -> str | None:
    """Chiave privata VAPID per le notifiche push, o None se non è configurata.

    Si genera una volta con `python -m scripts.chiavi_push`. Non viene mai stampata né
    registrata; cambiarla rende inutili le iscrizioni dei dispositivi già fatte.
    """
    return os.environ.get("VAPID_PRIVATE_KEY", "").strip() or None


_EMAIL = re.compile(r"[\w.+-]+@([\w-]+(?:\.[\w-]+)+)")
# Domini che i servizi push rifiutano: Apple risponde 403 BadJwtToken a un contatto finto.
_DOMINI_FINTI = ("example.com", "example.org", "example.net", "localhost", "esempio.it")


def _contatto_valido(testo: str) -> str | None:
    """Un contatto accettato dai servizi push (`mailto:indirizzo` o `https://sito`), o None.

    Ripulisce le forme comuni: "Doki Doki <avvisi@sito.it>", "mailto: avvisi@sito.it",
    un indirizzo senza "mailto:". Apple scarta spazi, parentesi angolari e domini finti.
    """
    testo = testo.strip()
    if testo.startswith("https://"):
        host = testo.removeprefix("https://").split("/")[0].split(":")[0].lower()
        if "." in host and not host.endswith((".local", *_DOMINI_FINTI)):
            return testo.rstrip("/")
        return None
    trovata = _EMAIL.search(testo)
    if trovata is None or trovata.group(1).lower().endswith(_DOMINI_FINTI):
        return None
    return f"mailto:{trovata.group(0)}"


def contatto_push() -> str:
    """Contatto mandato ai servizi push (Google, Apple, Mozilla) insieme alle notifiche.

    Va nel token VAPID (campo `sub`): Apple rifiuta le push se non è un mailto o un https
    valido. In ordine: VAPID_SUBJECT, il mittente delle email, l'indirizzo del sito.
    """
    for candidato in (os.environ.get("VAPID_SUBJECT", ""), os.environ.get("SMTP_FROM", "")):
        contatto = _contatto_valido(candidato)
        if contatto:
            return contatto
    return _contatto_valido(url_app()) or "https://github.com/ERVikingo/AppCarte"


def impostazioni_smtp() -> dict | None:
    """Server di posta per le email dell'app, oppure None se non è configurato."""
    host = os.environ.get("SMTP_HOST", "").strip()
    if not host:
        return None
    return {
        "host": host,
        "porta": int(os.environ.get("SMTP_PORT", "587")),
        "utente": os.environ.get("SMTP_USER", "").strip() or None,
        "password": os.environ.get("SMTP_PASSWORD", "") or None,
        "mittente": os.environ.get("SMTP_FROM", "").strip() or "noreply@localhost",
    }


def ebay_sandbox() -> bool:
    """True se EBAY_AMBIENTE=sandbox nel file .env (chiavi e server di prova di eBay).

    Il Sandbox serve a provare il collegamento: non ha gli annunci veri di eBay.it.
    Se la variabile manca o è altro, si usa la produzione.
    """
    return os.environ.get("EBAY_AMBIENTE", "").strip().lower() == "sandbox"


def chiavi_ebay() -> tuple[str, str] | None:
    """(client id, client secret) dell'app eBay, oppure None se non sono nel file .env.

    Non vengono mai stampati né registrati nei log.
    """
    id_app = os.environ.get("EBAY_CLIENT_ID", "").strip()
    segreto = os.environ.get("EBAY_CLIENT_SECRET", "").strip()
    if not id_app or not segreto or id_app.startswith(("change_me", "your_")):
        return None
    return id_app, segreto
