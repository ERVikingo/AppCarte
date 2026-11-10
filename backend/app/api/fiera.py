"""API della modalità fiera: la lista rapida di doppioni e di carte cercate, e il link per
condividerla con un altro collezionista.

- **Doppioni**: dal portafoglio, le copie in più della stessa carta nella stessa lingua (se ne
  tiene una, le altre sono da scambiare). Il doppione è la copia peggiore: si tiene la migliore,
  quindi condizione e prezzo sono quelli della condizione più bassa tra le copie.
- **Cercati**: la wishlist, con il prezzo di oggi (lo stesso di app/api/wishlist.py).

La lista condivisa (link pubblico, senza accesso) mostra nickname, doppioni e cercati con il
prezzo di oggi; mai costi d'acquisto, prezzi target, email o note.
"""

import secrets
from collections import defaultdict
from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.api.portafoglio import _etichetta_grading, _posizioni_dell_utente, _prezzi_di_riferimento
from app.api.wishlist import _carica, _con_prezzi
from app.db.modelli import CondivisioneFiera, PrezzoGiornaliero, Utente
from app.domain.regole import regole
from app.portafoglio.calcolo import CONDIZIONE_IPOTIZZATA, condizione_foil

router = APIRouter(prefix="/api/fiera", tags=["fiera"])

# Le copie che si tengono di ogni carta e lingua: le altre sono doppioni.
COPIE_DA_TENERE = 1


class CartaFiera(BaseModel):
    carta_id: int
    codice: str
    nome: str
    set_nome: str
    immagine_url: str | None
    rarita: str | None
    versione: str | None
    lingua: str | None  # None = qualsiasi (solo nei cercati)
    condizione: str  # quella del prezzo (per le gradate la società e il voto, es. "PSA 9")
    foil: bool = False  # la versione foil: il prezzo è quello della foil
    tipo: str = "carta"  # carta, oppure bustina, box, case, tin, mazzo
    prezzo: Decimal | None  # prezzo di oggi per carta, lingua e condizione
    lingua_prezzo: str | None  # da quale lingua viene il prezzo (con "qualsiasi")


class Doppione(CartaFiera):
    copie: int  # copie da scambiare
    copie_totali: int
    grading: str | None = None  # "PSA 9": una gradata non è doppione della stessa carta raw


class Cercato(CartaFiera):
    prezzo_target: Decimal | None
    sotto_target: bool


class CercatoPubblico(CartaFiera):
    pass


class Condivisione(BaseModel):
    token: str
    creata_il: str | None


class ListaFiera(BaseModel):
    nome: str
    data_prezzi: date | None
    doppioni: list[Doppione]
    cercati: list[Cercato]
    valore_doppioni: Decimal
    condivisione: Condivisione | None


class ListaCondivisa(BaseModel):
    nome: str
    # Per il pulsante "aggiungi agli amici"; None se non ha ancora scelto un nome utente.
    username: str | None = None
    foto_url: str | None
    data_prezzi: date | None
    doppioni: list[Doppione]
    cercati: list[CercatoPubblico]


def _nome_pubblico(utente: Utente) -> str:
    # Mai l'email: chi apre il link non deve poterla vedere.
    return utente.nome or "Un collezionista"


def _ordine_condizioni() -> dict[str, int]:
    return {c.codice: i for i, c in enumerate(regole().condizioni)}


def _dati_carta(carta) -> dict:
    return {
        "carta_id": carta.id,
        "codice": carta.codice,
        "nome": carta.nome,
        "set_nome": carta.set_carte.nome,
        "immagine_url": carta.immagine_url,
        "rarita": carta.rarita,
        "versione": carta.versione,
        "tipo": carta.tipo,
    }


def _doppioni(db: Session, utente: Utente) -> list[Doppione]:
    ordine = _ordine_condizioni()
    # Le gradate stanno a parte: una PSA 9 e la stessa carta raw non sono doppioni l'una dell'altra,
    # e due voti diversi nemmeno. Anche la foil sta a parte dalla stessa carta normale.
    gruppi: dict[tuple[int, str, str | None, bool], list] = defaultdict(list)
    for posizione in _posizioni_dell_utente(db, utente):
        rimaste = posizione.quantita - sum(v.quantita for v in posizione.vendite)
        if rimaste > 0:
            chiave = (
                posizione.carta_id,
                posizione.lingua,
                _etichetta_grading(posizione),
                posizione.foil,
            )
            gruppi[chiave].append((posizione, rimaste))

    scelti = []
    for (_, lingua, grading, foil), posizioni in gruppi.items():
        totali = sum(n for _, n in posizioni)
        if totali <= COPIE_DA_TENERE:
            continue
        if grading:
            peggiore = grading
        else:
            # Si tiene la copia migliore: il doppione ha la condizione peggiore del gruppo.
            peggiore = max(
                (p.condizione or CONDIZIONE_IPOTIZZATA for p, _ in posizioni),
                key=lambda c: ordine.get(c, -1),
            )
        scelti.append((posizioni[0][0].carta, lingua, peggiore, totali, grading, foil))

    def chiave_del_prezzo(carta, lingua: str, condizione: str, foil: bool):
        return (carta.id, lingua, condizione_foil(condizione) if foil else condizione)

    prezzi = _prezzi_di_riferimento(
        db, {chiave_del_prezzo(c, lingua, cond, foil) for c, lingua, cond, _, _, foil in scelti}
    )
    risultato = []
    for carta, lingua, condizione, totali, grading, foil in scelti:
        prezzo = prezzi.get(chiave_del_prezzo(carta, lingua, condizione, foil))
        risultato.append(
            Doppione(
                **_dati_carta(carta),
                lingua=lingua,
                condizione=condizione,
                prezzo=prezzo.valore if prezzo else None,
                lingua_prezzo=lingua if prezzo else None,
                copie=totali - COPIE_DA_TENERE,
                copie_totali=totali,
                grading=grading,
                foil=foil,
            )
        )
    # I più preziosi in alto: in fiera sono quelli che contano.
    risultato.sort(key=lambda d: (d.prezzo is None, -(d.prezzo or 0), d.codice))
    return risultato


def _cercati(db: Session, utente: Utente) -> list[Cercato]:
    voci = _carica(db, utente)
    risultato = [
        Cercato(
            **_dati_carta(voce.carta),
            lingua=d.lingua,
            condizione=d.condizione or CONDIZIONE_IPOTIZZATA,
            foil=d.foil,
            prezzo=d.prezzo_attuale,
            lingua_prezzo=d.lingua_prezzo,
            prezzo_target=d.prezzo_target,
            sotto_target=d.sotto_target,
        )
        for voce, d in zip(voci, _con_prezzi(db, voci), strict=True)
    ]
    risultato.sort(key=lambda c: (not c.sotto_target, c.prezzo is None, c.codice))
    return risultato


def _data_prezzi(db: Session) -> date | None:
    return db.scalar(select(func.max(PrezzoGiornaliero.data)))


def _condivisione(db: Session, utente: Utente) -> Condivisione | None:
    riga = db.get(CondivisioneFiera, utente.id)
    if riga is None:
        return None
    return Condivisione(
        token=riga.token, creata_il=riga.creata_il.isoformat() if riga.creata_il else None
    )


class Incroci(BaseModel):
    """Le carte di chi chiede, per segnare "ce l'hai anche tu", "la cerchi", "è un tuo doppione"
    sulle liste di un amico. Sono solo dati suoi: niente dell'amico passa di qui."""

    possedute: list[int]  # carta_id
    doppie: list[int]
    cercate: list[int]


@router.get("/incroci", response_model=Incroci)
def incroci(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    possedute = {
        p.carta_id
        for p in _posizioni_dell_utente(db, utente)
        if p.quantita - sum(v.quantita for v in p.vendite) > 0
    }
    return Incroci(
        possedute=sorted(possedute),
        doppie=sorted({d.carta_id for d in _doppioni(db, utente)}),
        cercate=sorted({v.carta_id for v in _carica(db, utente)}),
    )


@router.get("", response_model=ListaFiera)
def lista_fiera(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Doppioni e cercati dell'utente, con il prezzo di oggi. Il frontend la tiene anche offline."""
    doppioni = _doppioni(db, utente)
    return ListaFiera(
        nome=_nome_pubblico(utente),
        data_prezzi=_data_prezzi(db),
        doppioni=doppioni,
        cercati=_cercati(db, utente),
        valore_doppioni=sum((d.prezzo * d.copie for d in doppioni if d.prezzo), Decimal("0")),
        condivisione=_condivisione(db, utente),
    )


@router.post("/condivisione", response_model=Condivisione)
def crea_condivisione(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Crea il link pubblico della lista; se c'era già, ne crea uno nuovo e il vecchio smette
    di funzionare."""
    riga = db.get(CondivisioneFiera, utente.id)
    if riga is None:
        riga = CondivisioneFiera(utente_id=utente.id)
        db.add(riga)
    riga.token = secrets.token_urlsafe(18)
    riga.creata_il = func.now()
    db.commit()
    db.refresh(riga)
    return _condivisione(db, utente)


@router.delete("/condivisione", status_code=status.HTTP_204_NO_CONTENT)
def togli_condivisione(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    riga = db.get(CondivisioneFiera, utente.id)
    if riga is not None:
        db.delete(riga)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/condivisa/{token}", response_model=ListaCondivisa)
def lista_condivisa(token: str, db: Session = Depends(get_db)):
    """La lista di un altro collezionista, aperta dal suo link. Non serve l'accesso."""
    riga = db.scalar(
        select(CondivisioneFiera)
        .where(CondivisioneFiera.token == token)
        .options(joinedload(CondivisioneFiera.utente).joinedload(Utente.foto))
    )
    if riga is None or not riga.utente.attivo:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Link non valido o non più attivo.")
    utente = riga.utente
    return ListaCondivisa(
        nome=_nome_pubblico(utente),
        username=utente.username,
        foto_url=f"/api/foto/{utente.foto.chiave}" if utente.foto else None,
        data_prezzi=_data_prezzi(db),
        doppioni=_doppioni(db, utente),
        cercati=[
            CercatoPubblico(**c.model_dump(exclude={"prezzo_target", "sotto_target"}))
            for c in _cercati(db, utente)
        ],
    )
