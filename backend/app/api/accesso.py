"""API di accesso: registrazione, accesso, profilo, primo avvio (onboarding) e privacy.

Mancano ancora (card "Autenticazione utenti"): recupero password, protezione delle altre API,
limite ai tentativi di accesso.
"""

import re
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.carte import get_db
from app.db.modelli import Gioco, ImpostazioniPrivacy, Utente
from app.sicurezza import (
    MAX_BYTE_PASSWORD,
    crea_token,
    hash_password,
    utente_dal_token,
    verifica_password,
)

router = APIRouter(prefix="/api/accesso", tags=["accesso"])

MIN_CARATTERI_PASSWORD = 8
LINGUE_AMMESSE = ("it", "en", "ja", "fr", "de", "es", "zh", "ko", "pt")

# Controllo volutamente semplice: la verifica vera di un'email è mandarci un messaggio.
_FORMA_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _controlla_password(password: str) -> str:
    if len(password) < MIN_CARATTERI_PASSWORD:
        raise ValueError(f"La password deve avere almeno {MIN_CARATTERI_PASSWORD} caratteri.")
    if len(password.encode("utf-8")) > MAX_BYTE_PASSWORD:
        raise ValueError("La password è troppo lunga (massimo 72 byte).")
    return password


def _normalizza_email(email: str) -> str:
    email = email.strip().lower()
    if not _FORMA_EMAIL.match(email):
        raise ValueError("Email non valida.")
    return email


class DatiRegistrazione(BaseModel):
    email: str = Field(max_length=254)
    password: str
    nome: str | None = Field(default=None, max_length=100)

    @field_validator("email")
    @classmethod
    def _email(cls, email: str) -> str:
        return _normalizza_email(email)

    @field_validator("password")
    @classmethod
    def _password(cls, password: str) -> str:
        return _controlla_password(password)

    @field_validator("nome")
    @classmethod
    def _nome(cls, nome: str | None) -> str | None:
        return (nome or "").strip() or None


class DatiAccesso(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=1024)

    @field_validator("email")
    @classmethod
    def _email(cls, email: str) -> str:
        return email.strip().lower()


class Privacy(BaseModel):
    valore_totale_visibile: bool = False
    acquisti_visibili: bool = False
    portafoglio_visibile: bool = False


class DatiPrimoAvvio(BaseModel):
    giochi: list[str] = Field(min_length=1, max_length=20)
    lingue: list[str] = Field(default_factory=list, max_length=len(LINGUE_AMMESSE))
    privacy: Privacy = Field(default_factory=Privacy)

    @field_validator("lingue")
    @classmethod
    def _lingue(cls, lingue: list[str]) -> list[str]:
        sconosciute = [lingua for lingua in lingue if lingua not in LINGUE_AMMESSE]
        if sconosciute:
            raise ValueError(f"Lingue non riconosciute: {', '.join(sconosciute)}.")
        return list(dict.fromkeys(lingue))


class Profilo(BaseModel):
    id: int
    email: str
    nome: str | None
    giochi: list[str]
    lingue: list[str]
    privacy: Privacy
    onboarding_completato: bool


class RispostaAccesso(BaseModel):
    token: str
    utente: Profilo


def _profilo(utente: Utente) -> Profilo:
    p = utente.privacy
    return Profilo(
        id=utente.id,
        email=utente.email,
        nome=utente.nome,
        giochi=utente.giochi or [],
        lingue=utente.lingue_preferite or [],
        privacy=Privacy(
            valore_totale_visibile=p.valore_totale_visibile if p else False,
            acquisti_visibili=p.acquisti_visibili if p else False,
            portafoglio_visibile=p.portafoglio_visibile if p else False,
        ),
        onboarding_completato=utente.onboarding_completato_il is not None,
    )


def utente_corrente(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> Utente:
    """L'utente del token nell'intestazione Authorization, altrimenti 401."""
    non_autorizzato = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Accesso richiesto o scaduto.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    schema, _, token = (authorization or "").partition(" ")
    if schema.lower() != "bearer" or not token:
        raise non_autorizzato
    utente_id = utente_dal_token(token.strip())
    utente = db.get(Utente, utente_id) if utente_id is not None else None
    if utente is None or not utente.attivo:
        raise non_autorizzato
    return utente


@router.post("/registrati", response_model=RispostaAccesso, status_code=status.HTTP_201_CREATED)
def registrati(dati: DatiRegistrazione, db: Session = Depends(get_db)):
    if db.scalar(select(Utente.id).where(func.lower(Utente.email) == dati.email)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esiste già un account con questa email.")
    utente = Utente(
        email=dati.email,
        nome=dati.nome,
        password_hash=hash_password(dati.password),
        privacy=ImpostazioniPrivacy(),  # tutto privato di partenza
    )
    db.add(utente)
    db.commit()
    db.refresh(utente)
    return RispostaAccesso(token=crea_token(utente.id), utente=_profilo(utente))


@router.post("/accedi", response_model=RispostaAccesso)
def accedi(dati: DatiAccesso, db: Session = Depends(get_db)):
    utente = db.scalar(select(Utente).where(func.lower(Utente.email) == dati.email))
    # Si verifica sempre la password (anche senza utente) e il messaggio è uno solo:
    # chi prova non scopre se l'email è registrata.
    password_giusta = verifica_password(dati.password, utente.password_hash if utente else None)
    if utente is None or not password_giusta or not utente.attivo:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email o password non corrette.")
    return RispostaAccesso(token=crea_token(utente.id), utente=_profilo(utente))


@router.get("/io", response_model=Profilo)
def io(utente: Utente = Depends(utente_corrente)):
    return _profilo(utente)


@router.put("/io/primo-avvio", response_model=Profilo)
def primo_avvio(
    dati: DatiPrimoAvvio,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    esistenti = set(db.scalars(select(Gioco.codice).where(Gioco.codice.in_(dati.giochi))))
    sconosciuti = [g for g in dati.giochi if g not in esistenti]
    if sconosciuti:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Giochi non presenti nel catalogo: {', '.join(sconosciuti)}.",
        )
    utente.giochi = list(dict.fromkeys(dati.giochi))
    utente.lingue_preferite = dati.lingue
    if utente.privacy is None:
        utente.privacy = ImpostazioniPrivacy()
    for campo, valore in dati.privacy.model_dump().items():
        setattr(utente.privacy, campo, valore)
    if utente.onboarding_completato_il is None:
        utente.onboarding_completato_il = datetime.now(UTC)
    db.commit()
    db.refresh(utente)
    return _profilo(utente)


@router.put("/io/privacy", response_model=Profilo)
def aggiorna_privacy(
    dati: Privacy,
    utente: Utente = Depends(utente_corrente),
    db: Session = Depends(get_db),
):
    """Cosa del portafoglio possono vedere gli altri. Tutto privato finché l'utente non sceglie."""
    if utente.privacy is None:
        utente.privacy = ImpostazioniPrivacy()
    for campo, valore in dati.model_dump().items():
        setattr(utente.privacy, campo, valore)
    db.commit()
    db.refresh(utente)
    return _profilo(utente)
