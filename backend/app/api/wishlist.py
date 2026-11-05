"""API della wishlist: le carte che l'utente vuole, con il prezzo a cui le comprerebbe.

Ogni voce ha una lingua (vuota = qualsiasi), una condizione (vuota = Near Mint) e un prezzo
target facoltativo. Il prezzo attuale è lo stesso del portafoglio: la mediana CardTrader più
recente per carta, lingua e condizione. Con "qualsiasi lingua" vale la più economica tra le
lingue in cui il gioco esiste. Tutte le API richiedono l'accesso e vedono solo la wishlist
dell'utente che fa la richiesta.

Gli avvisi quando il prezzo scende sotto il target li manda app/notifiche/avvisi.py.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.api.portafoglio import _prezzi_di_riferimento
from app.db.modelli import Carta, DesiderioWishlist, Utente
from app.domain.regole import regole
from app.portafoglio.calcolo import (
    CONDIZIONE_IPOTIZZATA,
    ChiavePrezzo,
    PrezzoRiferimento,
    condizione_foil,
)

router = APIRouter(prefix="/api/wishlist", tags=["wishlist"])

MAX_PREZZO = Decimal("1000000")
MAX_VOCI = 500


class DatiDesiderio(BaseModel):
    carta_id: int
    lingua: str | None = Field(default=None, max_length=10)
    condizione: str | None = Field(default=None, max_length=10)
    foil: bool = False
    prezzo_target: Decimal | None = Field(
        default=None, ge=0, le=MAX_PREZZO, max_digits=12, decimal_places=2
    )
    note: str | None = Field(default=None, max_length=500)

    @field_validator("condizione")
    @classmethod
    def _condizione(cls, condizione: str | None) -> str | None:
        if condizione is None:
            return None
        attive = {v.codice for v in regole().condizioni if v.attiva}
        if condizione not in attive:
            raise ValueError(f"Condizione non riconosciuta: {condizione}.")
        return condizione

    @field_validator("note")
    @classmethod
    def _note(cls, note: str | None) -> str | None:
        return (note or "").strip() or None


class Desiderio(BaseModel):
    id: int
    carta_id: int
    codice: str
    nome: str
    immagine_url: str | None
    rarita: str | None
    versione: str | None
    set_nome: str
    gioco: str  # codice: dice in quali lingue si può volere la carta
    lingua: str | None  # None = qualsiasi
    condizione: str | None  # None = Near Mint
    foil: bool = False  # vuole la versione foil: vale il prezzo della foil
    foil_a_parte: bool = False  # la carta esiste sia normale sia foil
    prezzo_target: Decimal | None
    note: str | None
    creato_il: datetime | None
    # Prezzo di oggi, e da quale lingua viene (utile con "qualsiasi lingua")
    prezzo_attuale: Decimal | None
    lingua_prezzo: str | None
    n_offerte: int | None
    data_prezzo: date | None
    sotto_target: bool
    # Quanto manca al target: (attuale - target) / target, in percentuale. Negativo = sotto.
    distanza_percentuale: Decimal | None


class Wishlist(BaseModel):
    n_voci: int
    n_sotto_target: int
    voci: list[Desiderio]


def _controlla(db: Session, dati: DatiDesiderio) -> Carta:
    carta = db.scalar(
        select(Carta).where(Carta.id == dati.carta_id).options(joinedload(Carta.set_carte))
    )
    if carta is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carta non trovata.")
    if dati.foil and not carta.foil_a_parte:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Questa carta non ha una versione foil a parte."
        )
    if dati.lingua is not None:
        gioco = carta.set_carte.gioco
        if dati.lingua not in regole().lingue_del_gioco(gioco.codice):
            nome = next((v.nome for v in regole().lingue if v.codice == dati.lingua), dati.lingua)
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"{gioco.nome} non esiste in {nome.lower()}."
            )
    return carta


def _voce_dell_utente(db: Session, utente: Utente, voce_id: int) -> DesiderioWishlist:
    voce = db.scalar(
        select(DesiderioWishlist).where(
            DesiderioWishlist.id == voce_id, DesiderioWishlist.utente_id == utente.id
        )
    )
    if voce is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Carta non trovata nella wishlist.")
    return voce


def _doppione(db: Session, utente: Utente, dati: DatiDesiderio, escludi: int | None = None) -> bool:
    """La stessa carta, nella stessa lingua e condizione (e foil o no), c'è già."""
    query = select(DesiderioWishlist.id).where(
        DesiderioWishlist.utente_id == utente.id,
        DesiderioWishlist.carta_id == dati.carta_id,
        DesiderioWishlist.foil == dati.foil,
        DesiderioWishlist.lingua.is_(None)
        if dati.lingua is None
        else DesiderioWishlist.lingua == dati.lingua,
        DesiderioWishlist.condizione.is_(None)
        if dati.condizione is None
        else DesiderioWishlist.condizione == dati.condizione,
    )
    if escludi is not None:
        query = query.where(DesiderioWishlist.id != escludi)
    return db.scalar(query) is not None


def _chiavi(voce: DesiderioWishlist) -> list[ChiavePrezzo]:
    condizione = voce.condizione or CONDIZIONE_IPOTIZZATA
    if voce.foil:
        condizione = condizione_foil(condizione)
    if voce.lingua is not None:
        return [(voce.carta_id, voce.lingua, condizione)]
    lingue = regole().lingue_del_gioco(voce.carta.set_carte.gioco.codice)
    return [(voce.carta_id, lingua, condizione) for lingua in lingue]


def _desiderio(voce: DesiderioWishlist, prezzi: dict[ChiavePrezzo, PrezzoRiferimento]) -> Desiderio:
    trovati = [(chiave[1], prezzi[chiave]) for chiave in _chiavi(voce) if chiave in prezzi]
    # Con "qualsiasi lingua" conta la più economica.
    lingua_prezzo, prezzo = min(trovati, key=lambda t: t[1].valore) if trovati else (None, None)
    attuale = prezzo.valore if prezzo else None
    target = voce.prezzo_target
    distanza = None
    if attuale is not None and target:
        distanza = ((attuale - target) / target * 100).quantize(Decimal("0.1"))
    return Desiderio(
        id=voce.id,
        carta_id=voce.carta_id,
        codice=voce.carta.codice,
        nome=voce.carta.nome,
        immagine_url=voce.carta.immagine_url,
        rarita=voce.carta.rarita,
        versione=voce.carta.versione,
        set_nome=voce.carta.set_carte.nome,
        gioco=voce.carta.set_carte.gioco.codice,
        lingua=voce.lingua,
        condizione=voce.condizione,
        foil=voce.foil,
        foil_a_parte=voce.carta.foil_a_parte,
        prezzo_target=target,
        note=voce.note,
        creato_il=voce.creato_il,
        prezzo_attuale=attuale,
        lingua_prezzo=lingua_prezzo,
        n_offerte=prezzo.n_offerte if prezzo else None,
        data_prezzo=prezzo.data if prezzo else None,
        sotto_target=attuale is not None and target is not None and attuale <= target,
        distanza_percentuale=distanza,
    )


def _con_prezzi(db: Session, voci: list[DesiderioWishlist]) -> list[Desiderio]:
    chiavi = {chiave for voce in voci for chiave in _chiavi(voce)}
    prezzi = _prezzi_di_riferimento(db, chiavi)
    return [_desiderio(voce, prezzi) for voce in voci]


def _carica(db: Session, utente: Utente) -> list[DesiderioWishlist]:
    return list(
        db.scalars(
            select(DesiderioWishlist)
            .where(DesiderioWishlist.utente_id == utente.id)
            .options(joinedload(DesiderioWishlist.carta).joinedload(Carta.set_carte))
            .order_by(DesiderioWishlist.creato_il.desc(), DesiderioWishlist.id.desc())
        ).unique()
    )


@router.get("", response_model=Wishlist)
def wishlist(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Le voci della wishlist: prima quelle già sotto il target, poi le più recenti."""
    voci = _con_prezzi(db, _carica(db, utente))
    voci.sort(key=lambda v: not v.sotto_target)  # stabile: l'ordine di aggiunta resta
    return Wishlist(n_voci=len(voci), n_sotto_target=sum(v.sotto_target for v in voci), voci=voci)


@router.post("", response_model=Desiderio, status_code=status.HTTP_201_CREATED)
def aggiungi(
    dati: DatiDesiderio,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    _controlla(db, dati)
    if _doppione(db, utente, dati):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Questa carta è già nella wishlist con la stessa lingua e condizione.",
        )
    n_voci = len(_carica(db, utente))
    if n_voci >= MAX_VOCI:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"La wishlist può avere al massimo {MAX_VOCI} carte."
        )
    voce = DesiderioWishlist(utente_id=utente.id, **dati.model_dump())
    db.add(voce)
    db.commit()
    db.refresh(voce)
    return _con_prezzi(db, [voce])[0]


@router.put("/{voce_id}", response_model=Desiderio)
def modifica(
    voce_id: int,
    dati: DatiDesiderio,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    voce = _voce_dell_utente(db, utente, voce_id)
    _controlla(db, dati)
    if _doppione(db, utente, dati, escludi=voce.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Questa carta è già nella wishlist con la stessa lingua e condizione.",
        )
    nuovi = dati.model_dump()
    if any(getattr(voce, c) != nuovi[c] for c in ("lingua", "condizione", "foil", "prezzo_target")):
        # Cambia la soglia: il prossimo controllo avvisa di nuovo se ci si è sotto.
        voce.avvisato_il = voce.prezzo_avvisato = None
    for campo, valore in nuovi.items():
        setattr(voce, campo, valore)
    db.commit()
    db.refresh(voce)
    return _con_prezzi(db, [voce])[0]


@router.delete("/{voce_id}", status_code=status.HTTP_204_NO_CONTENT)
def togli(
    voce_id: int,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    db.delete(_voce_dell_utente(db, utente, voce_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
