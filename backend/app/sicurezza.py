"""Password e token di accesso.

Le password si salvano solo come hash bcrypt (mai in chiaro, mai nei log). Dopo l'accesso il
frontend riceve un token firmato (JWT, HS256) con dentro l'id dell'utente, la sua "versione" e la
scadenza, e lo rimanda in ogni richiesta come `Authorization: Bearer <token>`.

La versione serve a poter revocare i token: uscire o reimpostare la password la aumenta, e i token
emessi con la versione vecchia smettono di valere. Il token per reimpostare la password è di un
altro "scopo": non si può usare per entrare, e un token di accesso non reimposta niente.
"""

from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.config import chiave_segreta

ALGORITMO = "HS256"
DURATA_TOKEN = timedelta(days=7)
# Il link per reimpostare la password vale poco: arriva per email e può finire in mani sbagliate.
DURATA_TOKEN_RESET = timedelta(hours=1)

SCOPO_ACCESSO = "accesso"
SCOPO_RESET = "reset"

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


def _firma(
    utente_id: int, versione: int, scopo: str, durata: timedelta, adesso: datetime | None
) -> str:
    emesso = adesso or datetime.now(UTC)
    contenuto = {
        "sub": str(utente_id),
        "v": versione,
        "scopo": scopo,
        "iat": emesso,
        "exp": emesso + durata,
    }
    return jwt.encode(contenuto, chiave_segreta(), algorithm=ALGORITMO)


def _leggi(token: str, scopo: str) -> tuple[int, int] | None:
    try:
        contenuto = jwt.decode(
            token, chiave_segreta(), algorithms=[ALGORITMO], options={"require": ["exp", "sub"]}
        )
        # I token emessi prima di "scopo" e "v" sono di accesso, versione 0.
        if contenuto.get("scopo", SCOPO_ACCESSO) != scopo:
            return None
        return int(contenuto["sub"]), int(contenuto.get("v", 0))
    except (jwt.PyJWTError, ValueError, TypeError):
        return None


def crea_token(utente_id: int, adesso: datetime | None = None, versione: int = 0) -> str:
    """Token di accesso. `versione` è quella dell'utente: se cambia, il token non vale più."""
    return _firma(utente_id, versione, SCOPO_ACCESSO, DURATA_TOKEN, adesso)


def leggi_token(token: str) -> tuple[int, int] | None:
    """(id utente, versione) di un token di accesso valido, altrimenti None."""
    return _leggi(token, SCOPO_ACCESSO)


def utente_dal_token(token: str) -> int | None:
    """L'id dell'utente, oppure None se il token è scaduto, manomesso o malformato."""
    letto = leggi_token(token)
    return letto[0] if letto else None


def crea_token_reset(utente_id: int, versione: int, adesso: datetime | None = None) -> str:
    """Token per reimpostare la password. Si usa una volta sola: farlo aumenta la versione."""
    return _firma(utente_id, versione, SCOPO_RESET, DURATA_TOKEN_RESET, adesso)


def leggi_token_reset(token: str) -> tuple[int, int] | None:
    """(id utente, versione) di un token di reimpostazione valido, altrimenti None."""
    return _leggi(token, SCOPO_RESET)
