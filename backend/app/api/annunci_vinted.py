"""Annunci Vinted per le schede carta.

Gli annunci sono abbinati per CODICE carta (es. OP01-051), non per stampa: un codice può
corrispondere a più versioni (Alternate Art, ristampe...). Per questo qui si parla sempre di
"annunci con il codice", e nel dettaglio ogni annuncio porta gli indizi di versione del titolo.
"""

import re
import statistics
from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemi import (
    AnnuncioVinted,
    DettaglioVinted,
    RiassuntoVinted,
    VintedPerLingua,
)
from app.db.modelli import Annuncio
from app.mercato.abbinamento import indizi_versione

PIATTAFORMA = "vinted_it"
LETTERE = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
MASSIMO_ANNUNCI_MOSTRATI = 30


def codice_base(codice: str) -> str:
    """OP01-064b -> OP01-064: le lettere finali indicano la stampa, il titolo degli annunci no."""
    return re.sub(r"[A-Za-z]+$", "", codice)


def _validi():
    """Annunci che contano come singola carta, ancora in vendita."""
    return (
        Annuncio.piattaforma == PIATTAFORMA,
        Annuncio.stato == "in_vendita",
        Annuncio.scartato_motivo.is_(None),
        Annuncio.codice_estratto.is_not(None),
    )


def codici_con_annunci(db: Session) -> set[str]:
    return set(db.scalars(select(Annuncio.codice_estratto).where(*_validi()).distinct()))


def _riassumi(prezzi: list[float]) -> RiassuntoVinted | None:
    if not prezzi:
        return None
    return RiassuntoVinted(
        n_annunci=len(prezzi),
        minimo=min(prezzi),
        mediana=float(statistics.median(prezzi)),
        massimo=max(prezzi),
    )


def riassunti_per_codice(db: Session, codici: set[str]) -> dict[str, RiassuntoVinted]:
    """Per ogni codice, minimo, mediana e massimo degli annunci validi."""
    if not codici:
        return {}
    prezzi: dict[str, list[float]] = defaultdict(list)
    for codice, prezzo in db.execute(
        select(Annuncio.codice_estratto, Annuncio.prezzo).where(
            *_validi(), Annuncio.codice_estratto.in_(codici)
        )
    ):
        prezzi[codice].append(float(prezzo))
    return {codice: r for codice, p in prezzi.items() if (r := _riassumi(p))}


def dettaglio_vinted(db: Session, codice_carta: str) -> DettaglioVinted:
    codice = codice_base(codice_carta)
    righe = db.scalars(
        select(Annuncio)
        .where(*_validi(), Annuncio.codice_estratto == codice)
        .order_by(Annuncio.prezzo)
    ).all()

    per_lingua: dict[str | None, list[float]] = defaultdict(list)
    for r in righe:
        per_lingua[r.lingua].append(float(r.prezzo))

    scartati = dict(
        db.execute(
            select(Annuncio.scartato_motivo, func.count())
            .where(
                Annuncio.piattaforma == PIATTAFORMA,
                Annuncio.codice_estratto == codice,
                Annuncio.scartato_motivo.is_not(None),
            )
            .group_by(Annuncio.scartato_motivo)
        ).all()
    )
    ultima: datetime | None = db.scalar(
        select(func.max(Annuncio.ultima_vista)).where(Annuncio.piattaforma == PIATTAFORMA)
    )
    mostrati = righe[:MASSIMO_ANNUNCI_MOSTRATI]
    return DettaglioVinted(
        codice=codice,
        riassunto=_riassumi([float(r.prezzo) for r in righe]),
        per_lingua=[
            VintedPerLingua(
                lingua=lingua,
                n_annunci=len(prezzi),
                minimo=min(prezzi),
                mediana=float(statistics.median(prezzi)),
            )
            for lingua, prezzi in sorted(per_lingua.items(), key=lambda v: (-len(v[1]), str(v[0])))
        ],
        annunci=[
            AnnuncioVinted(
                titolo=r.titolo,
                prezzo=float(r.prezzo),
                condizione=r.condizione_originale,
                lingua=r.lingua,
                indizi=indizi_versione(r.titolo),
                url=r.url,
            )
            for r in mostrati
        ],
        n_annunci_mostrati=len(mostrati),
        scartati=scartati,
        ultima_passata=ultima,
    )
