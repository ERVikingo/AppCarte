"""API del registro acquisti: cosa ha comprato l'utente, a che prezzo e in che condizione.

Ogni acquisto è una posizione del portafoglio: quante copie, il costo per copia ("quanto
l'hai pagata") e le spese accessorie totali. Tutte le API richiedono l'accesso e lavorano
solo sugli acquisti dell'utente che ha fatto la richiesta.

Mancano ancora le vendite (card "Vendite registrate e P&L realizzato") e i prodotti sigillati
(card "Prodotti sigillati e carte gradate").
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.db.modelli import Carta, PosizionePortafoglio, Ubicazione, Utente
from app.domain.regole import regole

router = APIRouter(prefix="/api/portafoglio", tags=["portafoglio"])

MAX_QUANTITA = 10_000
MAX_COSTO = Decimal("1000000")


def _codici_attivi(voci) -> set[str]:
    return {voce.codice for voce in voci if voce.attiva}


class DatiAcquisto(BaseModel):
    carta_id: int
    quantita: int = Field(ge=1, le=MAX_QUANTITA)
    lingua: str = Field(max_length=10)
    condizione: str | None = Field(default=None, max_length=10)
    costo_unitario: Decimal = Field(ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2)
    spese: Decimal = Field(
        default=Decimal("0"), ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2
    )
    data_acquisto: date | None = None
    ubicazione_id: int | None = None
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("lingua")
    @classmethod
    def _lingua(cls, lingua: str) -> str:
        if lingua not in _codici_attivi(regole().lingue):
            raise ValueError(f"Lingua non riconosciuta: {lingua}.")
        return lingua

    @field_validator("condizione")
    @classmethod
    def _condizione(cls, condizione: str | None) -> str | None:
        if condizione is None:
            return None
        if condizione not in _codici_attivi(regole().condizioni):
            raise ValueError(f"Condizione non riconosciuta: {condizione}.")
        return condizione

    @field_validator("note")
    @classmethod
    def _note(cls, note: str | None) -> str | None:
        return (note or "").strip() or None


class Acquisto(BaseModel):
    id: int
    carta_id: int
    codice: str
    nome: str
    quantita: int
    lingua: str
    condizione: str | None
    costo_unitario: Decimal
    spese: Decimal
    costo_totale: Decimal
    data_acquisto: date | None
    ubicazione_id: int | None
    note: str | None
    copie_vendute: int

    @classmethod
    def da_posizione(cls, posizione: PosizionePortafoglio) -> "Acquisto":
        vendute = sum(vendita.quantita for vendita in posizione.vendite)
        return cls(
            id=posizione.id,
            carta_id=posizione.carta_id,
            codice=posizione.carta.codice,
            nome=posizione.carta.nome,
            quantita=posizione.quantita,
            lingua=posizione.lingua,
            condizione=posizione.condizione,
            costo_unitario=posizione.costo_unitario,
            spese=posizione.spese,
            costo_totale=posizione.costo_unitario * posizione.quantita + posizione.spese,
            data_acquisto=posizione.data_acquisto,
            ubicazione_id=posizione.ubicazione_id,
            note=posizione.note,
            copie_vendute=vendute,
        )


def _posizione_dell_utente(db: Session, utente: Utente, acquisto_id: int) -> PosizionePortafoglio:
    posizione = db.scalar(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.id == acquisto_id, PosizionePortafoglio.utente_id == utente.id)
        .options(joinedload(PosizionePortafoglio.carta), joinedload(PosizionePortafoglio.vendite))
    )
    if posizione is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Acquisto non trovato.")
    return posizione


def _controlla_riferimenti(db: Session, utente: Utente, dati: DatiAcquisto) -> None:
    if db.get(Carta, dati.carta_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carta non trovata.")
    if dati.ubicazione_id is not None:
        ubicazione = db.get(Ubicazione, dati.ubicazione_id)
        if ubicazione is None or ubicazione.utente_id != utente.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ubicazione non trovata.")


def _applica(posizione: PosizionePortafoglio, dati: DatiAcquisto) -> None:
    posizione.carta_id = dati.carta_id
    posizione.quantita = dati.quantita
    posizione.lingua = dati.lingua
    posizione.condizione = dati.condizione
    posizione.costo_unitario = dati.costo_unitario
    posizione.spese = dati.spese
    posizione.data_acquisto = dati.data_acquisto
    posizione.ubicazione_id = dati.ubicazione_id
    posizione.note = dati.note


def _ricarica(db: Session, posizione: PosizionePortafoglio) -> Acquisto:
    db.commit()
    db.refresh(posizione)
    db.refresh(posizione, attribute_names=["carta", "vendite"])
    return Acquisto.da_posizione(posizione)


@router.get("/acquisti", response_model=list[Acquisto])
def elenco_acquisti(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizioni = db.scalars(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.utente_id == utente.id)
        .options(joinedload(PosizionePortafoglio.carta), joinedload(PosizionePortafoglio.vendite))
        .order_by(
            PosizionePortafoglio.data_acquisto.desc().nulls_last(),
            PosizionePortafoglio.id.desc(),
        )
    ).unique()
    return [Acquisto.da_posizione(posizione) for posizione in posizioni]


@router.post("/acquisti", response_model=Acquisto, status_code=status.HTTP_201_CREATED)
def aggiungi_acquisto(
    dati: DatiAcquisto,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    _controlla_riferimenti(db, utente, dati)
    posizione = PosizionePortafoglio(utente_id=utente.id)
    _applica(posizione, dati)
    db.add(posizione)
    return _ricarica(db, posizione)


@router.put("/acquisti/{acquisto_id}", response_model=Acquisto)
def modifica_acquisto(
    acquisto_id: int,
    dati: DatiAcquisto,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizione = _posizione_dell_utente(db, utente, acquisto_id)
    _controlla_riferimenti(db, utente, dati)
    vendute = sum(vendita.quantita for vendita in posizione.vendite)
    if dati.quantita < vendute:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Hai già venduto {vendute} copie di questo acquisto: la quantità non può essere "
            "inferiore.",
        )
    _applica(posizione, dati)
    return _ricarica(db, posizione)


@router.delete("/acquisti/{acquisto_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_acquisto(
    acquisto_id: int,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizione = _posizione_dell_utente(db, utente, acquisto_id)
    if posizione.vendite:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Questo acquisto ha vendite collegate: non si può eliminare.",
        )
    db.delete(posizione)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
