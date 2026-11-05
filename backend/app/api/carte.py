"""API di lettura: elenco set, ricerca carte e scheda carta con prezzi."""

import hashlib
import math
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import case, func, or_, select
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
from app.cache import Cache, get_cache, ricorda
from app.db.modelli import (
    TIPO_CARTA,
    Carta,
    Gioco,
    PrezzoFoil,
    PrezzoGiornaliero,
    PrezzoGradata,
    SetCarte,
)
from app.db.sessione import nuova_sessione
from app.limite import limite_catalogo
from app.mercato.vinted import GIOCO_ANNUNCI
from app.prezzi.gradate import etichetta_grading


def _cache_del_browser(risposta: Response) -> None:
    """Per un minuto il browser non richiede la stessa cosa, per dieci la usa e poi la aggiorna."""
    risposta.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=600"


# Il catalogo è pubblico e uguale per tutti: il limite per IP lo protegge dalle raffiche.
router = APIRouter(
    prefix="/api", dependencies=[Depends(limite_catalogo), Depends(_cache_del_browser)]
)

CONDIZIONE_BASE = "NM"
# Le risposte pesanti si tengono in cache per qualche minuto. Il giorno dei prezzi è nella chiave,
# quindi dopo l'aggiornamento giornaliero le risposte vecchie non vengono più usate.
TTL_RISPOSTE = 1800
# Giochi, set e rarità cambiano solo con l'importazione del catalogo.
TTL_ELENCHI = 3600
# L'ultimo giorno con prezzi si chiede a ogni richiesta, anche a quelle già in cache.
TTL_ULTIMO_GIORNO = 60


def get_db() -> Iterator[Session]:
    with nuova_sessione() as db:
        yield db


# Senza un gioco scelto i giochi possono avere ultimi giorni diversi: per ogni carta vale il suo.
GIORNI_FINESTRA_SENZA_GIOCO = 7


def _ultimo_aggiornamento(db: Session, gioco: str | None = None) -> date | None:
    """L'ultimo giorno con prezzi, del gioco indicato: non tutti si aggiornano lo stesso giorno."""
    codice = gioco.strip().lower() if gioco else None

    def calcola() -> date | None:
        if not codice:
            return db.scalar(select(func.max(PrezzoGiornaliero.data)))
        return db.scalar(
            select(PrezzoGiornaliero.data)
            .join(Carta, Carta.id == PrezzoGiornaliero.carta_id)
            .join(SetCarte, SetCarte.id == Carta.set_id)
            .join(Gioco, Gioco.id == SetCarte.gioco_id)
            .where(func.lower(Gioco.codice) == codice)
            .order_by(PrezzoGiornaliero.data.desc())
            .limit(1)
        )

    return ricorda(("ultimo_giorno", codice), TTL_ULTIMO_GIORNO, calcola)


def _migliori_nm(righe: list[PrezzoGiornaliero]) -> dict[str, PrezzoGiornaliero]:
    """Per ogni lingua la riga Near Mint con più offerte (ce ne possono essere due: Mint e NM)."""
    migliori: dict[str, PrezzoGiornaliero] = {}
    for riga in righe:
        attuale = migliori.get(riga.lingua)
        if attuale is None or riga.n_offerte > attuale.n_offerte:
            migliori[riga.lingua] = riga
    return migliori


# ---- Quanto è famosa una carta ----
#
# Vendite e visualizzazioni non sono pubbliche: CardTrader non le dà. Si stimano dal mercato: una
# carta famosa ha tante offerte (chi vende sa che si vende) e vale parecchio.
#     punti = offerte di ogni condizione x radice del valore
# La radice perché il prezzo non deve schiacciare il resto, il tetto perché un'offerta sola
# "parcheggiata" a 2 milioni di euro non vale una classifica.
TETTO_VALORE_POPOLARITA = 1000


def _dati_popolarita(ultimo: date | None):
    """Per carta: offerte del giorno e valore. Il valore è il più basso tra le condizioni: una sola
    offerta Near Mint a 10.000 € non fa di una carta comune da pochi euro una carta famosa."""
    valore = func.min(PrezzoGiornaliero.valore)
    return (
        select(
            PrezzoGiornaliero.carta_id.label("carta_id"),
            func.sum(PrezzoGiornaliero.n_offerte).label("offerte"),
            case((valore > TETTO_VALORE_POPOLARITA, TETTO_VALORE_POPOLARITA), else_=valore).label(
                "valore"
            ),
        )
        .where(PrezzoGiornaliero.data == ultimo)
        .group_by(PrezzoGiornaliero.carta_id)
    )


# I punti dei set di ogni gioco, ricalcolati quando cambia il suo giorno dei prezzi.
_punti_set: dict[str | None, tuple[date | None, dict[int, float]]] = {}


def _punti_dei_set(db: Session, gioco: str | None, ultimo: date | None) -> dict[int, float]:
    """Un set è famoso quanto la somma delle sue carte."""
    giorno, punti = _punti_set.get(gioco, (None, {}))
    if giorno == ultimo and punti:
        return punti
    carte = _dati_popolarita(ultimo).subquery()
    query = (
        select(Carta.set_id, carte.c.offerte, carte.c.valore)
        .join(carte, carte.c.carta_id == Carta.id)
        .where(Carta.tipo == TIPO_CARTA)
    )
    if gioco:
        query = (
            query.join(SetCarte, SetCarte.id == Carta.set_id)
            .join(Gioco, Gioco.id == SetCarte.gioco_id)
            .where(func.lower(Gioco.codice) == gioco.strip().lower())
        )
    punti = {}
    for set_id, offerte, valore in db.execute(query):
        punti[set_id] = punti.get(set_id, 0.0) + float(offerte) * math.sqrt(float(valore))
    _punti_set[gioco] = (ultimo, punti)
    return punti


def _chiave_cache(nome: str, richiesta: Request, ultimo: date | None) -> str:
    """Chiave di una risposta: nome della risorsa, giorno dei prezzi e tutti i parametri."""
    parametri = urlencode(sorted(richiesta.query_params.multi_items()))
    impronta = hashlib.sha256(f"{ultimo}|{parametri}".encode()).hexdigest()
    return f"risposta:{nome}:{impronta}"


def _con_cache(cache: Cache | None, chiave: str, calcola: Callable[[], Any]) -> Any:
    """La risposta in cache o, se non c'è, quella calcolata adesso (e messa in cache)."""
    if cache is None:
        return calcola()
    in_cache = cache.leggi(chiave)
    if in_cache is not None:
        return in_cache
    risposta = calcola()
    cache.scrivi(chiave, jsonable_encoder(risposta), TTL_ELENCHI)
    return risposta


def _come_testo_libero(testo: str) -> str:
    """Rende innocui % e _ in un testo da cercare con LIKE."""
    return testo.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@router.get("/giochi", response_model=list[GiocoConConteggio])
def elenco_giochi(
    richiesta: Request,
    db: Session = Depends(get_db),
    cache: Cache | None = Depends(get_cache),
):
    """I giochi attivi nel catalogo, per il filtro della ricerca."""

    def calcola() -> list[GiocoConConteggio]:
        righe = db.execute(
            select(Gioco, func.count(Carta.id))
            .join(SetCarte, SetCarte.gioco_id == Gioco.id)
            .join(Carta, (Carta.set_id == SetCarte.id) & (Carta.tipo == TIPO_CARTA))
            .where(Gioco.attivo.is_(True))
            .group_by(Gioco.id)
            # Nell'ordine in cui sono entrati nel catalogo: il primo è quello proposto di default.
            .order_by(Gioco.id)
        ).all()
        return [GiocoConConteggio(codice=g.codice, nome=g.nome, n_carte=n) for g, n in righe]

    chiave = _chiave_cache("giochi", richiesta, _ultimo_aggiornamento(db))
    return _con_cache(cache, chiave, calcola)


@router.get("/set", response_model=list[SetConConteggio])
def elenco_set(
    richiesta: Request,
    gioco: str | None = Query(None, description="solo i set di questo gioco, es. onepiece"),
    ordina: str = Query("codice", pattern="^(codice|popolari)$"),
    db: Session = Depends(get_db),
    cache: Cache | None = Depends(get_cache),
):
    ultimo = _ultimo_aggiornamento(db, gioco)

    def calcola() -> list[SetConConteggio]:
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
        if ordina == "popolari":
            punti = _punti_dei_set(db, gioco, ultimo)
            righe = sorted(righe, key=lambda r: -punti.get(r[0].id, 0.0))
        return [
            SetConConteggio(codice=s.codice, nome=s.nome, gioco=codice_gioco, n_carte=n)
            for s, codice_gioco, n in righe
        ]

    return _con_cache(cache, _chiave_cache("set", richiesta, ultimo), calcola)


@router.get("/rarita", response_model=list[str])
def elenco_rarita(
    richiesta: Request,
    gioco: str | None = Query(None, description="solo le rarità di questo gioco, es. pokemon"),
    db: Session = Depends(get_db),
    cache: Cache | None = Depends(get_cache),
):
    """Le rarità presenti nel catalogo, per il filtro della ricerca."""

    def calcola() -> list[str]:
        query = select(Carta.rarita).where(Carta.rarita.is_not(None), Carta.tipo == TIPO_CARTA)
        if gioco:
            query = (
                query.join(SetCarte, SetCarte.id == Carta.set_id)
                .join(Gioco, Gioco.id == SetCarte.gioco_id)
                .where(func.lower(Gioco.codice) == gioco.strip().lower())
            )
        return list(db.scalars(query.distinct().order_by(Carta.rarita)))

    chiave = _chiave_cache("rarita", richiesta, _ultimo_aggiornamento(db, gioco))
    return _con_cache(cache, chiave, calcola)


@router.get("/carte", response_model=ListaCarte)
def cerca_carte(
    richiesta: Request,
    q: str | None = Query(
        None, description="parole nel nome, nel codice o nella versione: devono esserci tutte"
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
    ordina: str = Query("set", pattern="^(set|nome|prezzo_alto|prezzo_basso|popolari)$"),
    con_prezzi: bool = Query(False, description="solo carte con almeno un prezzo"),
    con_vinted: bool = Query(False, description="solo carte con annunci Vinted abbinati"),
    limite: int = Query(48, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    cache: Cache | None = Depends(get_cache),
):
    ultimo = _ultimo_aggiornamento(db, gioco)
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
    # Ogni parola cercata deve stare nel nome, nel codice o nella versione ("kid op01" trova
    # OP01-051 Kid, "round1 promo" le carte della versione "ROUND1 Promo")
    for parola in (q or "").split():
        modello = f"%{_come_testo_libero(parola)}%"
        filtro = filtro.where(
            Carta.nome.ilike(modello, escape="\\")
            | Carta.codice.ilike(modello, escape="\\")
            | Carta.versione.ilike(modello, escape="\\")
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
    if ordina == "popolari":
        famosa = _dati_popolarita(ultimo).subquery()
        filtro = filtro.outerjoin(famosa, famosa.c.carta_id == Carta.id)
        # offerte² x valore: stesso ordine di offerte x radice del valore, senza la radice in SQL
        punti = famosa.c.offerte * famosa.c.offerte * famosa.c.valore
        ordine = (punti.desc().nulls_last(), Carta.id)
    elif ordina == "prezzo_alto" and prezzo is not None:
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
        dal_giorno = ultimo if gioco else ultimo - timedelta(days=GIORNI_FINESTRA_SENZA_GIOCO)
        for riga in db.scalars(
            select(PrezzoGiornaliero).where(
                PrezzoGiornaliero.carta_id.in_([c.id for c in carte]),
                PrezzoGiornaliero.data >= dal_giorno,
                PrezzoGiornaliero.data <= ultimo,
                PrezzoGiornaliero.condizione == CONDIZIONE_BASE,
            )
        ):
            prezzi_per_carta.setdefault(riga.carta_id, []).append(riga)
        for carta_id, righe in prezzi_per_carta.items():
            piu_recente = max(r.data for r in righe)
            prezzi_per_carta[carta_id] = [r for r in righe if r.data == piu_recente]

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


def _prezzi_foil(db: Session, carta: Carta) -> list[PrezzoRiga]:
    """I prezzi della versione foil dell'ultimo giorno in cui ci sono."""
    if not carta.foil_a_parte:
        return []
    ultimo = db.scalar(select(func.max(PrezzoFoil.data)).where(PrezzoFoil.carta_id == carta.id))
    if ultimo is None:
        return []
    righe = db.scalars(
        select(PrezzoFoil)
        .where(PrezzoFoil.carta_id == carta.id, PrezzoFoil.data == ultimo)
        .order_by(PrezzoFoil.lingua, PrezzoFoil.n_offerte.desc())
    )
    return [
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
        for p in righe
    ]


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
    cache: Cache | None = Depends(get_cache),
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

    # Dello storico serve solo il Near Mint; le altre condizioni solo dell'ultimo giorno.
    ultimo_giorno = (
        select(func.max(PrezzoGiornaliero.data))
        .where(PrezzoGiornaliero.carta_id == carta.id)
        .scalar_subquery()
    )
    tutti = db.scalars(
        select(PrezzoGiornaliero)
        .where(
            PrezzoGiornaliero.carta_id == carta.id,
            or_(
                PrezzoGiornaliero.condizione == CONDIZIONE_BASE,
                PrezzoGiornaliero.data == ultimo_giorno,
            ),
        )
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

    gioco = carta.set_carte.gioco
    con_annunci = bool(carta.codice) and carta.tipo == TIPO_CARTA and gioco.codice == GIOCO_ANNUNCI
    return CartaDettaglio(
        id=carta.id,
        codice=carta.codice,
        nome=carta.nome,
        rarita=carta.rarita,
        versione=carta.versione,
        immagine_url=carta.immagine_url,
        set=SetRiassunto(codice=carta.set_carte.codice, nome=carta.set_carte.nome),
        tipo=carta.tipo,
        gioco=gioco.nome,
        gioco_codice=gioco.codice,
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
        foil_a_parte=carta.foil_a_parte,
        foil=_prezzi_foil(db, carta),
        # Gli annunci Vinted ed eBay si abbinano per codice carta: i sigillati non ne hanno.
        vinted=dettaglio_vinted(db, carta) if con_annunci else None,
        ebay=dettaglio_ebay(db, carta) if con_annunci else None,
    )
