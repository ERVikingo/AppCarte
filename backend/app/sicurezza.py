"""Password e token di accesso.

Le password si salvano solo come hash bcrypt (mai in chiaro, mai nei log). Dopo l'accesso il
frontend riceve un token firmato (JWT, HS256) con dentro solo l'id dell'utente e la scadenza,
e lo rimanda in ogni richiesta come `Authorization: Bearer <token>`.
"""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.config import chiave_segreta

ALGORITMO = "HS256"
DURATA_TOKEN = timedelta(days=7)

# bcrypt usa solo i primi 72 byte: oltre, due password diverse darebbero lo stesso hash.
MAX_BYTE_PASSWORD = 72

# Hash di una password a caso: quando l'email non esiste si verifica comunque contro questo,
# così la risposta impiega lo stesso tempo e non rivela quali email sono registrate.
_HASH_FINTO = bcrypt.hashpw(b"nessun-utente-con-questa-email", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verifica_password(password: str, hash_salvato: str | None) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), (hash_salvato or _HASH_FINTO).encode())
    except ValueError:
        return False


def crea_token(utente_id: int, adesso: datetime | None = None) -> str:
    emesso = adesso or datetime.now(UTC)
    contenuto = {"sub": str(utente_id), "iat": emesso, "exp": emesso + DURATA_TOKEN}
    return jwt.encode(contenuto, chiave_segreta(), algorithm=ALGORITMO)


def utente_dal_token(token: str) -> int | None:
    """L'id dell'utente, oppure None se il token è scaduto, manomesso o malformato."""
    try:
        contenuto = jwt.decode(
            token, chiave_segreta(), algorithms=[ALGORITMO], options={"require": ["exp", "sub"]}
        )
        return int(contenuto["sub"])
    except (jwt.PyJWTError, ValueError):
        return None
