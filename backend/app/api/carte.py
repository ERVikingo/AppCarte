"""API di lettura: elenco set, ricerca carte e scheda carta con prezzi."""

import hashlib
from collections.abc import Iterator
from datetime import date
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.annunci_vinted import (
    carte_con_annunci,
    dettaglio_ebay,
    dettaglio_vinted,
    riassunti_per_carta,
)
from app.api.schemi import (
    CartaDettaglio,
    CartaInLista,
    GiocoConConteggio,
    ListaCarte,
    PrezzoGradataRiga,
    PrezzoRiga,
    PuntoStorico,
    SetConConteggio,
    SetRiassunto,
)
from app.cache import CacheRedis, get_cache
from app.db.modelli import TIPO_CARTA, Carta, Gioco, PrezzoGiornaliero, PrezzoGradata, SetCarte
from app.db.sessione import nuova_sessione
from app.limite import limite_catalogo
from app.prezzi.gradate import etichetta_grading

# Il catalogo è pubblico e uguale per tutti: il limite per IP lo protegge dalle raffiche.
router = APIRouter(prefix="/api", dependencies=[Depends(limite_catalogo)])

CONDIZIONE_BASE = "NM"
# Le risposte pesanti si tengono in cache per qualche minuto. Il giorno dei prezzi è nella chiave,
# quindi dopo l'aggiornamento giornaliero le risposte vecchie non vengono più usate.
TTL_RISPOSTE = 300


def get_db() -> Iterator[Session]:
    with nuova_sessione() as db:
        yield db


def _ultimo_aggiornamento(db: Session) -> date | None:
    return db.scalar(select(func.max(PrezzoGiornaliero.data)))


def _migliori_nm(righe: list[PrezzoGiornaliero]) -> dict[str, PrezzoGiornaliero]:
    """Per ogni lingua la riga Near Mint con più offerte (ce ne possono essere due: Mint e NM)."""
    migliori: dict[str, PrezzoGiornaliero] = {}
    for riga in righe:
        attuale = migliori.get(riga.lingua)
        if attuale is None or riga.n_offerte > attuale.n_offerte:
            migliori[riga.lingua] = riga
    return migliori


def _chiave_cache(nome: str, richiesta: Request, ultimo: date | None) -> str:
    """Chiave di una risposta: nome della risorsa, giorno dei prezzi e tutti i parametri."""
    parametri = urlencode(sorted(richiesta.query_params.multi_items()))
    impronta = hashlib.sha256(f"{ultimo}|{parametri}".encode()).hexdigest()
    return f"risposta:{nome}:{impronta}"


def _come_testo_libero(testo: str) -> str:
    """Rende innocui % e _ in un testo da cercare con LIKE."""
    return testo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/giochi", response_model=list[GiocoConConteggio])
def elenco_giochi(db: Session = Depends(get_db)):
    """I giochi attivi nel catalogo, per il filtro della ricerca."""
    righe = db.execute(
        select(Gioco, func.count(Carta.id))
        .join(SetCarte, SetCarte.gioco_id == Gioco.id)
        .join(Carta, (Carta.set_id == SetCarte.id) & (Carta.tipo == TIPO_CARTA))
        .where(Gioco.attivo.is_(True))
        .group_by(Gioco.id)
        .order_by(Gioco.codice)
    ).all()
    return [GiocoConConteggio(codice=g.codice, nome=g.nome, n_carte=n) for g, n in righe]


@router.get("/set", response_model=list[SetConConteggio])
def elenco_set(
    gioco: str | None = Query(None, description="solo i set di questo gioco, es. onepiece"),
    db: Session = Depends(get_db),
):
    query = (
        select(SetCarte, Gioco.codice, func.count(Carta.id))
        .join(Gioco, Gioco.id == SetCarte.gioco_id)
        .outerjoin(Carta, (Carta.set_id == SetCarte.id) & (Carta.tipo == TIPO_CARTA))
        .group_by(SetCarte.id, Gioco.codice)
        .order_by(Gioco.codice, SetCarte.codice)
    )
    if gioco:
        query = query.where(func.lower(Gioco.codice) == gioco.strip().lower())
    righe = db.execute(query).all()
    return [
        SetConConteggio(codice=s.codice, nome=s.nome, gioco=gioco, n_carte=n)
        for s, gioco, n in righe
    ]


@router.get("/rarita", response_model=list[str])
def elenco_rarita(db: Session = Depends(get_db)):
    """Le rarità presenti nel catalogo, per il filtro della ricerca."""
    return list(
        db.scalars(
            select(Carta.rarita)
            .where(Carta.rarita.is_not(None), Carta.tipo == TIPO_CARTA)
            .distinct()
            .order_by(Carta.rarita)
        )
    )


@router.get("/carte", response_model=ListaCarte)
def cerca_carte(
    richiesta: Request,
    q: str | None = Query(
        None, description="parole nel nome o nel codice carta: devono esserci tutte"
    ),
    gioco: str | None = Query(None, description="codice del gioco, es. onepiece"),
    tipo: str = Query(
        "carta",
        pattern="^(carta|sigillati|tutti|bustina|box|case|tin|mazzo)$",
        description="carta (default), sigillati (tutti i tipi), un tipo di sigillato o tutti",
    ),
    set: str | None = Query(None, description="codice del set, es. op01"),
    rarita: str | None = Query(None, description="rarità esatta, es. Super Rare"),
    lingua: str | None = Query(None, description="solo carte con un prezzo NM in questa lingua"),
    prezzo_min: float | None = Query(None, ge=0, description="prezzo NM minimo in euro"),
    prezzo_max: float | None = Query(None, ge=0, description="prezzo NM massimo in euro"),
    ordina: str = Query("set", pattern="^(set|nome|prezzo_alto|prezzo_basso)$"),
    con_prezzi: bool = Query(False, description="solo carte con almeno un prezzo"),
    con_vinted: bool = Query(False, description="solo carte con annunci Vinted abbinati"),
    limite: int = Query(48, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    cache: CacheRedis | None = Depends(get_cache),
):
    ultimo = _ultimo_aggiornamento(db)
    chiave_cache = _chiave_cache("carte", richiesta, ultimo)
    if cache is not None:
        in_cache = cache.leggi(chiave_cache)
        if in_cache is not None:
            return in_cache
    filtro = select(Carta).join(SetCarte, SetCarte.id == Carta.set_id)
    if tipo == "sigillati":
        filtro = filtro.where(Carta.tipo != TIPO_CARTA)
    elif tipo != "tutti":
        filtro = filtro.where(Carta.tipo == tipo)
    # Ogni parola cercata deve stare nel nome o nel codice ("kid op01" trova OP01-051 Kid)
    for parola in (q or "").split():
        modello = f"%{_come_testo_libero(parola)}%"
        filtro = filtro.where(
            Carta.nome.ilike(modello, escape="\\") | Carta.codice.ilike(modello, escape="\\")
        )
    if gioco:
        filtro = filtro.join(Gioco, Gioco.id == SetCarte.gioco_id).where(
            func.lower(Gioco.codice) == gioco.strip().lower()
        )
    if set:
        filtro = filtro.where(func.lower(SetCarte.codice) == set.strip().lower())
    if rarita:
        filtro = filtro.where(Carta.rarita == rarita)

    # Prezzo di riferimento di ogni carta: il valore NM più basso dell'ultimo giorno ("da"),
    # oppure quella della lingua scelta. Serve per filtrare e ordinare per prezzo.
    serve_prezzo = lingua or prezzo_min is not None or prezzo_max is not None
    serve_prezzo = serve_prezzo or ordina in ("prezzo_alto", "prezzo_basso")
    prezzo = None
    if serve_prezzo:
        sotto = select(
            PrezzoGiornaliero.carta_id,
            func.min(PrezzoGiornaliero.valore).label("valore"),
        ).where(
            PrezzoGiornaliero.data == ultimo,
            PrezzoGiornaliero.condizione == CONDIZIONE_BASE,
        )
        if lingua:
            sotto = sotto.where(PrezzoGiornaliero.lingua == lingua.strip().lower())
        prezzo = sotto.group_by(PrezzoGiornaliero.carta_id).subquery()
        filtro = filtro.join(prezzo, prezzo.c.carta_id == Carta.id)
        if prezzo_min is not None:
            filtro = filtro.where(prezzo.c.valore >= prezzo_min)
        if prezzo_max is not None:
            filtro = filtro.where(prezzo.c.valore <= prezzo_max)
    if con_prezzi:
        filtro = filtro.where(Carta.prezzi.any())
    if con_vinted:
        filtro = filtro.where(Carta.id.in_(carte_con_annunci()))

    totale = db.scalar(select(func.count()).select_from(filtro.subquery()))
    if ordina == "prezzo_alto" and prezzo is not None:
        ordine = (prezzo.c.valore.desc(), Carta.id)
    elif ordina == "prezzo_basso" and prezzo is not None:
        ordine = (prezzo.c.valore.asc(), Carta.id)
    elif ordina == "nome":
        ordine = (Carta.nome, Carta.id)
    else:
        ordine = (SetCarte.codice, Carta.codice, Carta.nome, Carta.id)
    carte = db.scalars(
        filtro.options(joinedload(Carta.set_carte)).order_by(*ordine).limit(limite).offset(offset)
    ).all()

    prezzi_per_carta: dict[int, list[PrezzoGiornaliero]] = {}
    if carte and ultimo:
        for riga in db.scalars(
            select(PrezzoGiornaliero).where(
                PrezzoGiornaliero.carta_id.in_([c.id for c in carte]),
                PrezzoGiornaliero.data == ultimo,
                PrezzoGiornaliero.condizione == CONDIZIONE_BASE,
            )
        ):
            prezzi_per_carta.setdefault(riga.carta_id, []).append(riga)

    riassunti = riassunti_per_carta(db, {c.id for c in carte})

    risposta = ListaCarte(
        totale=totale,
        limite=limite,
        offset=offset,
        ultimo_aggiornamento=ultimo,
        carte=[
            CartaInLista(
                id=c.id,
                codice=c.codice,
                nome=c.nome,
                rarita=c.rarita,
                versione=c.versione,
                immagine_url=c.immagine_url,
                set=SetRiassunto(codice=c.set_carte.codice, nome=c.set_carte.nome),
                tipo=c.tipo,
                prezzi_nm={
                    lingua: float(r.valore)
                    for lingua, r in sorted(_migliori_nm(prezzi_per_carta.get(c.id, [])).items())
                },
                vinted=riassunti.get(c.id),
            )
            for c in carte
        ],
    )
    if cache is not None:
        cache.scrivi(chiave_cache, risposta.model_dump(mode="json"), TTL_RISPOSTE)
    return risposta


def _prezzi_gradate(db: Session, carta: Carta) -> list[PrezzoGradataRiga]:
    """I prezzi per società e voto dell'ultimo giorno in cui ci sono, per lingua."""
    ultimo = db.scalar(
        select(func.max(PrezzoGradata.data)).where(PrezzoGradata.carta_id == carta.id)
    )
    if ultimo is None:
        return []
    righe = db.scalars(
        select(PrezzoGradata)
        .where(PrezzoGradata.carta_id == carta.id, PrezzoGradata.data == ultimo)
        .order_by(PrezzoGradata.lingua, PrezzoGradata.societa, PrezzoGradata.voto.desc())
    )
    return [
        PrezzoGradataRiga(
            data=p.data,
            lingua=p.lingua,
            societa=p.societa,
            voto=float(p.voto),
            grading=etichetta_grading(p.societa, p.voto),
            n_offerte=p.n_offerte,
            minimo=float(p.prezzo_min),
            mediana=float(p.prezzo_mediana),
            massimo=float(p.prezzo_max),
            valore=float(p.valore),
        )
        for p in righe
    ]


@router.get("/carte/{carta_id}", response_model=CartaDettaglio)
def scheda_carta(
    carta_id: int,
    richiesta: Request,
    db: Session = Depends(get_db),
    cache: CacheRedis | None = Depends(get_cache),
):
    chiave_cache = _chiave_cache(f"scheda:{carta_id}", richiesta, _ultimo_aggiornamento(db))
    if cache is not None:
        in_cache = cache.leggi(chiave_cache)
        if in_cache is not None:
            return in_cache
    risposta = _scheda_carta(db, carta_id)
    if cache is not None:
        cache.scrivi(chiave_cache, risposta.model_dump(mode="json"), TTL_RISPOSTE)
    return risposta


def _scheda_carta(db: Session, carta_id: int) -> CartaDettaglio:
    carta = db.scalar(
        select(Carta)
        .where(Carta.id == carta_id)
        .options(joinedload(Carta.set_carte).joinedload(SetCarte.gioco))
    )
    if carta is None:
        raise HTTPException(status_code=404, detail="Carta non trovata")

    tutti = db.scalars(
        select(PrezzoGiornaliero)
        .where(PrezzoGiornaliero.carta_id == carta.id)
        .order_by(PrezzoGiornaliero.data, PrezzoGiornaliero.lingua)
    ).all()
    ultimo = max((p.data for p in tutti), default=None)

    ordine_condizioni = {"NM": 0, "EX": 1, "GD": 2, "LP": 3, "PL": 4, "PO": 5}
    ultimi = sorted(
        (p for p in tutti if p.data == ultimo),
        key=lambda p: (
            p.lingua,
            ordine_condizioni.get(p.condizione or "", 9),
            p.condizione_originale,
        ),
    )

    nm_per_giorno: dict[tuple[date, str], list[PrezzoGiornaliero]] = {}
    for p in tutti:
        if p.condizione == CONDIZIONE_BASE:
            nm_per_giorno.setdefault((p.data, p.lingua), []).append(p)
    storico = [
        PuntoStorico(
            data=giorno,
            lingua=lingua,
            valore=float(migliore.valore),
            n_offerte=migliore.n_offerte,
        )
        for (giorno, lingua), righe in sorted(nm_per_giorno.items())
        for migliore in [max(righe, key=lambda r: r.n_offerte)]
    ]

    con_annunci = bool(carta.codice) and carta.tipo == TIPO_CARTA
    return CartaDettaglio(
        id=carta.id,
        codice=carta.codice,
        nome=carta.nome,
        rarita=carta.rarita,
        versione=carta.versione,
        immagine_url=carta.immagine_url,
        set=SetRiassunto(codice=carta.set_carte.codice, nome=carta.set_carte.nome),
        tipo=carta.tipo,
        gioco=carta.set_carte.gioco.nome,
        cardmarket_ids=carta.cardmarket_ids or [],
        tcgplayer_id=carta.tcgplayer_id,
        cardtrader_id=carta.cardtrader_id,
        prezzi=[
            PrezzoRiga(
                data=p.data,
                lingua=p.lingua,
                condizione=p.condizione,
                condizione_originale=p.condizione_originale,
                fonte=p.fonte,
                n_offerte=p.n_offerte,
                minimo=float(p.prezzo_min),
                mediana=float(p.prezzo_mediana),
                valore=float(p.valore),
                massimo=float(p.prezzo_max),
            )
            for p in ultimi
        ],
        storico_nm=storico,
        gradate=_prezzi_gradate(db, carta),
        # Gli annunci Vinted ed eBay si abbinano per codice carta: i sigillati non ne hanno.
        vinted=dettaglio_vinted(db, carta) if con_annunci else None,
        ebay=dettaglio_ebay(db, carta) if con_annunci else None,
    )
