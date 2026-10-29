"""Pezzi condivisi tra registrazione, amicizie e profili: blocchi, codice d'invito, amicizia.

Stanno qui (e non in app/api/amicizie.py) perché la registrazione, che sta in accesso.py, ne
ha bisogno e amicizie.py a sua volta importa accesso.py.
"""

import secrets

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.db.modelli import Amicizia, Blocco, Utente


def coppia(tabella, a: int, b: int, primo: str, secondo: str):
    """Condizione "la riga è tra a e b", in qualunque direzione."""
    return or_(
        and_(getattr(tabella, primo) == a, getattr(tabella, secondo) == b),
        and_(getattr(tabella, primo) == b, getattr(tabella, secondo) == a),
    )


def ci_sono_blocchi(db: Session, a: int, b: int) -> bool:
    """Uno dei due ha bloccato l'altro."""
    return (
        db.scalar(
            select(func.count())
            .select_from(Blocco)
            .where(coppia(Blocco, a, b, "bloccante_id", "bloccato_id"))
        )
        > 0
    )


def rapporto(db: Session, a: int, b: int) -> Amicizia | None:
    return db.scalar(
        select(Amicizia).where(coppia(Amicizia, a, b, "richiedente_id", "destinatario_id"))
    )


def sono_amici(db: Session, a: int, b: int) -> bool:
    r = rapporto(db, a, b)
    return r is not None and r.stato == "accettata"


def nuovo_codice_invito() -> str:
    return secrets.token_urlsafe(16)


def codice_invito_di(db: Session, utente: Utente) -> str:
    """Il codice del link d'invito dell'utente; la prima volta lo crea."""
    if utente.codice_invito is None:
        utente.codice_invito = nuovo_codice_invito()
        db.commit()
    return utente.codice_invito


def utente_da_codice(db: Session, codice: str) -> Utente | None:
    return db.scalar(
        select(Utente).where(Utente.codice_invito == codice.strip(), Utente.attivo.is_(True))
    )


def collega_come_amici(db: Session, invitante_id: int, ospite_id: int) -> None:
    """Rende amici due utenti subito: l'invito è il consenso di chi l'ha mandato.

    Una richiesta in attesa o rifiutata tra i due diventa un'amicizia. Non fa commit.
    """
    esistente = rapporto(db, invitante_id, ospite_id)
    if esistente is None:
        db.add(Amicizia(richiedente_id=invitante_id, destinatario_id=ospite_id, stato="accettata"))
    else:
        esistente.stato = "accettata"
