"""Annunci Vinted per le schede carta.

Ogni annuncio è abbinato a una STAMPA precisa (vedi app/mercato/stampe.py), non solo al codice:
lo stesso codice esiste in più versioni (Alternate Art, ristampe...) con prezzi molto diversi.
Nella scheda di una stampa si contano solo gli annunci abbinati a lei. Quelli con lo stesso
codice ma stampa non determinata si mostrano a parte e non entrano mai nei prezzi.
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
from app.db.modelli import Annuncio, Carta
from app.mercato.abbinamento import indizi_versione
from app.mercato.stampe import AMBIGUO, PREZZO_ANOMALO

PIATTAFORMA = "vinted_it"
MASSIMO_ANNUNCI_MOSTRATI = 30


def codice_base(codice: str) -> str:
    """OP01-064b -> OP01-064: le lettere finali indicano la stampa, il titolo degli annunci no."""
    return re.sub(r"[A-Za-z]+$", "", codice)


def _in_vendita():
    """Annunci che contano come singola carta, ancora in vendita."""
    return (
        Annuncio.piattaforma == PIATTAFORMA,
        Annuncio.stato == "in_vendita",
        Annuncio.scartato_motivo.is_(None),
        Annuncio.codice_estratto.is_not(None),
    )


def _abbinati():
    return (*_in_vendita(), Annuncio.carta_id.is_not(None))


def carte_con_annunci():
    """Sottoquery degli id delle carte con almeno un annuncio abbinato."""
    return select(Annuncio.carta_id).where(*_abbinati()).distinct()


def _riassumi(prezzi: list[float]) -> RiassuntoVinted | None:
    if not prezzi:
        return None
    return RiassuntoVinted(
        n_annunci=len(prezzi),
        minimo=min(prezzi),
        mediana=float(statistics.median(prezzi)),
        massimo=max(prezzi),
    )


def riassunti_per_carta(db: Session, carte_id: set[int]) -> dict[int, RiassuntoVinted]:
    """Per ogni carta, minimo, mediana e massimo degli annunci abbinati a lei."""
    if not carte_id:
        return {}
    prezzi: dict[int, list[float]] = defaultdict(list)
    for carta_id, prezzo in db.execute(
        select(Annuncio.carta_id, Annuncio.prezzo).where(
            *_abbinati(), Annuncio.carta_id.in_(carte_id)
        )
    ):
        prezzi[carta_id].append(float(prezzo))
    return {carta_id: r for carta_id, p in prezzi.items() if (r := _riassumi(p))}


def _in_risposta(r: Annuncio) -> AnnuncioVinted:
    return AnnuncioVinted(
        titolo=r.titolo,
        prezzo=float(r.prezzo),
        condizione=r.condizione_originale,
        lingua=r.lingua,
        indizi=indizi_versione(r.titolo),
        abbinamento=r.abbinamento,
        url=r.url,
    )


def dettaglio_vinted(db: Session, carta: Carta) -> DettaglioVinted:
    codice = codice_base(carta.codice)
    righe = db.scalars(
        select(Annuncio)
        .where(*_abbinati(), Annuncio.carta_id == carta.id)
        .order_by(Annuncio.prezzo)
    ).all()
    incerti = db.scalars(
        select(Annuncio)
        .where(
            *_in_vendita(),
            Annuncio.codice_estratto == codice,
            Annuncio.carta_id.is_(None),
            Annuncio.abbinamento.in_((AMBIGUO, PREZZO_ANOMALO)),
        )
        .order_by(Annuncio.prezzo)
    ).all()
    altre_stampe = db.scalar(
        select(func.count())
        .select_from(Annuncio)
        .where(*_abbinati(), Annuncio.codice_estratto == codice, Annuncio.carta_id != carta.id)
    )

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
        annunci=[_in_risposta(r) for r in mostrati],
        n_annunci_mostrati=len(mostrati),
        incerti=[_in_risposta(r) for r in incerti[:MASSIMO_ANNUNCI_MOSTRATI]],
        n_incerti=len(incerti),
        n_altre_stampe=altre_stampe or 0,
        scartati=scartati,
        ultima_passata=ultima,
    )
