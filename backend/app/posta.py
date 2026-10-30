"""Invio delle email dell'app (per ora solo il recupero password).

Se il server di posta è configurato (SMTP_HOST nel .env) l'email parte davvero. Altrimenti, in
sviluppo, il link si stampa nel log del backend, così si può provare tutto senza posta; in
produzione senza posta non parte niente e si registra un errore (senza il link).
"""

import logging
import smtplib
from collections.abc import Callable
from email.message import EmailMessage

from app.config import impostazioni_smtp, in_sviluppo, url_app

log = logging.getLogger(__name__)

# Una funzione (destinatario, token) che invia l'email: i test ne passano una finta.
InviaReset = Callable[[str, str], None]


def link_reimpostazione(token: str) -> str:
    # Il token sta nel frammento (#): non arriva al server del sito, ai suoi log né al Referer.
    return f"{url_app()}/reimposta-password#token={token}"


def invia_reset_password(destinatario: str, token: str) -> None:
    link = link_reimpostazione(token)
    smtp = impostazioni_smtp()
    if smtp is None:
        if in_sviluppo():
            log.warning(
                "Email non configurata. Link per reimpostare la password di %s: %s",
                destinatario,
                link,
            )
        else:
            log.error("Email non configurata (SMTP_HOST): impossibile inviare il recupero password")
        return

    messaggio = EmailMessage()
    messaggio["Subject"] = "Reimposta la tua password"
    messaggio["From"] = smtp["mittente"]
    messaggio["To"] = destinatario
    messaggio.set_content(
        "Hai chiesto di reimpostare la password di Doki Doki.\n\n"
        f"Apri questo link entro un'ora:\n{link}\n\n"
        "Se non sei stato tu, ignora questo messaggio: la tua password resta com'è."
    )
    try:
        with smtplib.SMTP(smtp["host"], smtp["porta"], timeout=15) as server:
            server.starttls()
            if smtp["utente"]:
                server.login(smtp["utente"], smtp["password"] or "")
            server.send_message(messaggio)
    except (OSError, smtplib.SMTPException):
        # Il link non va nel log: chi legge i log non deve poter prendere un account.
        log.exception("Invio dell'email di recupero password fallito")


def invia_email(destinatario: str, oggetto: str, testo: str) -> bool:
    """Un'email di solo testo (es. gli avvisi di prezzo). True se è partita.

    Senza server di posta, in sviluppo il contenuto va nel log; in produzione non parte niente.
    """
    smtp = impostazioni_smtp()
    if smtp is None:
        if in_sviluppo():
            log.warning("Email non configurata. A %s: %s\n%s", destinatario, oggetto, testo)
        return False
    messaggio = EmailMessage()
    messaggio["Subject"] = oggetto
    messaggio["From"] = smtp["mittente"]
    messaggio["To"] = destinatario
    messaggio.set_content(testo)
    try:
        with smtplib.SMTP(smtp["host"], smtp["porta"], timeout=15) as server:
            server.starttls()
            if smtp["utente"]:
                server.login(smtp["utente"], smtp["password"] or "")
            server.send_message(messaggio)
    except (OSError, smtplib.SMTPException):
        log.exception("Invio dell'email '%s' fallito", oggetto)
        return False
    return True


def get_invia_reset() -> InviaReset:
    """Dipendenza FastAPI: i test la sostituiscono con una funzione che non invia niente."""
    return invia_reset_password
