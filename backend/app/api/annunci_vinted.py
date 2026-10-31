"""Annunci Vinted ed eBay.it per le schede carta (stesse regole per le due piattaforme).

Sono tutti annunci IN VENDITA, cioè prezzi richiesti: le vendite concluse di eBay non sono
disponibili (API riservata ai partner, vedi docs/studio-fattibilita-ebay-vinted.md).

Ogni annuncio è abbinato a una STAMPA precisa (vedi app/mercato/stampe.py), non solo al codice:
lo stesso codice esiste in più versioni (Alternate Art, ristampe...) con prezzi molto diversi.
Nella scheda di una stampa si contano solo gli annunci abbinati a lei. Quelli con lo stesso
codice ma stampa non determinata si mostrano a parte e non entrano mai nei prezzi.

L'ordine degli annunci: prima quelli che nel titolo hanno il nome della carta, poi quelli con il
solo codice, in fondo quelli che nominano un altro personaggio (vedi app/mercato/nomi.py).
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
from app.cache import ricorda
from app.db.modelli import Annuncio, Carta
from app.mercato.abbinamento import indizi_versione
from app.mercato.nomi import ALTRO, GIUSTO, IndiceNomi
from app.mercato.stampe import ESITI_INCERTI
from app.mercato.vinted import nomi_del_gioco

PIATTAFORMA = "vinted_it"
PIATTAFORMA_EBAY = "ebay_it"
MASSIMO_ANNUNCI_MOSTRATI = 30
# Servono a ogni scheda e sono lenti da leggere, ma cambiano di rado: scansioni e catalogo.
TTL_DATI_ANNUNCI = 3600


def codice_base(codice: str) -> str:
    """OP01-064b -> OP01-064: le lettere finali indicano la stampa, il titolo degli annunci no."""
    return re.sub(r"[A-Za-z]+$", "", codice)


def _in_vendita(piattaforma: str = PIATTAFORMA):
    """Annunci che contano come singola carta, ancora in vendita."""
    return (
        Annuncio.piattaforma == piattaforma,
        Annuncio.stato == "in_vendita",
        Annuncio.scartato_motivo.is_(None),
        Annuncio.codice_estratto.is_not(None),
    )


def _abbinati(piattaforma: str = PIATTAFORMA):
    return (*_in_vendita(piattaforma), Annuncio.carta_id.is_not(None))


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


_ORDINE_NOME = {GIUSTO: 0, None: 1, ALTRO: 2}


def _in_risposta(r: Annuncio, nome: str | None) -> AnnuncioVinted:
    return AnnuncioVinted(
        titolo=r.titolo,
        prezzo=float(r.prezzo),
        condizione=r.condizione_originale,
        lingua=r.lingua,
        indizi=indizi_versione(r.titolo),
        abbinamento=r.abbinamento,
        nome_nel_titolo=nome,
        spedizione=float(r.spedizione) if r.spedizione is not None else None,
        data=r.data_evento,
        url=r.url,
    )


def _ordinati(annunci: list[Annuncio], nome_carta: str, indice: IndiceNomi) -> list[AnnuncioVinted]:
    """Prima il nome giusto, poi il solo codice, in fondo un altro personaggio; poi per prezzo."""
    con_nome = [(r, indice.nome_nel_titolo(r.titolo, nome_carta)) for r in annunci]
    con_nome.sort(key=lambda v: (_ORDINE_NOME[v[1]], v[0].prezzo))
    return [_in_risposta(r, nome) for r, nome in con_nome[:MASSIMO_ANNUNCI_MOSTRATI]]


def dettaglio_vinted(db: Session, carta: Carta, piattaforma: str = PIATTAFORMA) -> DettaglioVinted:
    """Gli annunci di una piattaforma per la scheda di una stampa (Vinted di default)."""
    codice = codice_base(carta.codice)
    righe = db.scalars(
        select(Annuncio)
        .where(*_abbinati(piattaforma), Annuncio.carta_id == carta.id)
        .order_by(Annuncio.prezzo)
    ).all()
    incerti = db.scalars(
        select(Annuncio)
        .where(
            *_in_vendita(piattaforma),
            Annuncio.codice_estratto == codice,
            Annuncio.carta_id.is_(None),
            Annuncio.abbinamento.in_(ESITI_INCERTI),
        )
        .order_by(Annuncio.prezzo)
    ).all()
    altre_stampe = db.scalar(
        select(func.count())
        .select_from(Annuncio)
        .where(
            *_abbinati(piattaforma),
            Annuncio.codice_estratto == codice,
            Annuncio.carta_id != carta.id,
        )
    )

    per_lingua: dict[str | None, list[float]] = defaultdict(list)
    for r in righe:
        per_lingua[r.lingua].append(float(r.prezzo))

    scartati = dict(
        db.execute(
            select(Annuncio.scartato_motivo, func.count())
            .where(
                Annuncio.piattaforma == piattaforma,
                Annuncio.codice_estratto == codice,
                Annuncio.scartato_motivo.is_not(None),
            )
            .group_by(Annuncio.scartato_motivo)
        ).all()
    )
    ultima: datetime | None = ricorda(
        ("ultima_passata", piattaforma),
        TTL_DATI_ANNUNCI,
        lambda: db.scalar(
            select(func.max(Annuncio.ultima_vista)).where(Annuncio.piattaforma == piattaforma)
        ),
    )
    indice = ricorda("indice_nomi", TTL_DATI_ANNUNCI, lambda: IndiceNomi(nomi_del_gioco(db)))
    mostrati = _ordinati(list(righe), carta.nome, indice)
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
        annunci=mostrati,
        n_annunci_mostrati=len(mostrati),
        incerti=_ordinati(list(incerti), carta.nome, indice),
        n_incerti=len(incerti),
        n_altre_stampe=altre_stampe or 0,
        scartati=scartati,
        ultima_passata=ultima,
    )


def dettaglio_ebay(db: Session, carta: Carta) -> DettaglioVinted:
    """Gli annunci attivi di eBay.it per la scheda di una stampa."""
    return dettaglio_vinted(db, carta, PIATTAFORMA_EBAY)
