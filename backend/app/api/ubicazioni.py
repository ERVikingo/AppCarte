"""API delle ubicazioni: dove sta fisicamente ogni carta (raccoglitore, scatola, cassaforte...).

Si assegna a un acquisto con il campo `ubicazione_id` del registro acquisti. Tutte le API
richiedono l'accesso e lavorano solo sulle ubicazioni dell'utente.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.db.modelli import PosizionePortafoglio, Ubicazione, Utente

router = APIRouter(prefix="/api/portafoglio/ubicazioni", tags=["portafoglio"])

TipoUbicazione = Literal["raccoglitore", "scatola", "cassaforte", "altro"]


class DatiUbicazione(BaseModel):
    nome: str = Field(min_length=1, max_length=100)
    tipo: TipoUbicazione = "altro"
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("nome")
    @classmethod
    def _nome(cls, nome: str) -> str:
        nome = nome.strip()
        if not nome:
            raise ValueError("Il nome non può essere vuoto.")
        return nome

    @field_validator("note")
    @classmethod
    def _note(cls, note: str | None) -> str | None:
        return (note or "").strip() or None


class UbicazioneConContenuto(BaseModel):
    id: int
    nome: str
    tipo: str
    note: str | None
    n_acquisti: int  # acquisti messi qui, anche se in parte venduti
    n_copie: int  # copie ancora in portafoglio

    @classmethod
    def da_ubicazione(cls, ubicazione: Ubicazione) -> "UbicazioneConContenuto":
        copie = sum(
            max(p.quantita - sum(v.quantita for v in p.vendite), 0) for p in ubicazione.posizioni
        )
        return cls(
            id=ubicazione.id,
            nome=ubicazione.nome,
            tipo=ubicazione.tipo,
            note=ubicazione.note,
            n_acquisti=len(ubicazione.posizioni),
            n_copie=copie,
        )


def _caricabile(utente_id: int):
    return (
        select(Ubicazione)
        .where(Ubicazione.utente_id == utente_id)
        .options(selectinload(Ubicazione.posizioni).selectinload(PosizionePortafoglio.vendite))
    )


def _dell_utente(db: Session, utente: Utente, ubicazione_id: int) -> Ubicazione:
    ubicazione = db.scalar(_caricabile(utente.id).where(Ubicazione.id == ubicazione_id))
    if ubicazione is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ubicazione non trovata.")
    return ubicazione


def _nome_libero(db: Session, utente: Utente, nome: str, tranne_id: int | None = None) -> None:
    trovata = db.scalar(
        select(Ubicazione.id).where(Ubicazione.utente_id == utente.id, Ubicazione.nome == nome)
    )
    if trovata is not None and trovata != tranne_id:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Hai già un'ubicazione chiamata «{nome}».")


@router.get("", response_model=list[UbicazioneConContenuto])
def elenco_ubicazioni(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    ubicazioni = db.scalars(_caricabile(utente.id).order_by(Ubicazione.nome)).all()
    return [UbicazioneConContenuto.da_ubicazione(u) for u in ubicazioni]


@router.post("", response_model=UbicazioneConContenuto, status_code=status.HTTP_201_CREATED)
def crea_ubicazione(
    dati: DatiUbicazione,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    _nome_libero(db, utente, dati.nome)
    ubicazione = Ubicazione(utente_id=utente.id, **dati.model_dump())
    db.add(ubicazione)
    db.commit()
    return UbicazioneConContenuto.da_ubicazione(_dell_utente(db, utente, ubicazione.id))


@router.put("/{ubicazione_id}", response_model=UbicazioneConContenuto)
def modifica_ubicazione(
    ubicazione_id: int,
    dati: DatiUbicazione,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    ubicazione = _dell_utente(db, utente, ubicazione_id)
    _nome_libero(db, utente, dati.nome, tranne_id=ubicazione.id)
    ubicazione.nome = dati.nome
    ubicazione.tipo = dati.tipo
    ubicazione.note = dati.note
    db.commit()
    return UbicazioneConContenuto.da_ubicazione(_dell_utente(db, utente, ubicazione_id))


@router.delete("/{ubicazione_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_ubicazione(
    ubicazione_id: int,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    ubicazione = _dell_utente(db, utente, ubicazione_id)
    if ubicazione.posizioni:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Ci sono acquisti in questa ubicazione: spostali prima di eliminarla.",
        )
    db.delete(ubicazione)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
