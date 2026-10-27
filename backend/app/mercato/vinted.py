"""Raccolta PILOTA degli annunci di Vinted.it. Progetto privato.

Vinted non ha un'API pubblica per leggere il catalogo e i suoi termini d'uso vietano lo scraping
senza autorizzazione (vedi docs/studio-fattibilita-ebay-vinted.md). Per questo il pilota:

- è spento di default: va acceso con VINTED_ABILITATO=true nel file .env (interruttore);
- fa pochissime richieste, lente, e sempre dal PC di casa (da server in cloud Vinted blocca);
- parte con richieste oneste (User-Agent che dice cos'è) e, solo se vengono bloccate, riprova
  come un browser (scelta esplicita del proprietario del progetto, modalità "auto");
- se anche così viene bloccato SI FERMA e non riprova per 6 ore: niente proxy, niente CAPTCHA;
- salva solo ciò che serve ai prezzi: titolo, prezzo, condizione, link. Niente nomi utente né foto.
"""

import logging
import os
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.cache import CacheRedis
from app.db.modelli import Annuncio, Carta, PrezzoGiornaliero, SetCarte
from app.db.sessione import nuova_sessione
from app.mercato.abbinamento import Analisi, analizza_titolo
from app.mercato.pagina_vinted import URL_SITO, AnnuncioLetto, leggi_pagina
from app.mercato.stampe import Scelta, Stampa, scegli_stampa

log = logging.getLogger(__name__)

PIATTAFORMA = "vinted_it"
URL_CATALOGO = f"{URL_SITO}/catalog"
USER_AGENT_ONESTO = "AppCarte-pilota/0.1 (uso privato; progetto personale)"
MODALITA_VALIDE = ("auto", "onesto", "browser")
CHIAVE_BLOCCO = "vinted:blocco"
DURATA_BLOCCO = 6 * 3600  # dopo un blocco il pilota resta fermo per 6 ore


class VintedBloccato(RuntimeError):
    """Vinted ha bloccato o rifiutato la richiesta: il pilota si ferma."""


class VintedSpento(RuntimeError):
    """L'interruttore VINTED_ABILITATO non è acceso."""


def abilitato() -> bool:
    return os.environ.get("VINTED_ABILITATO", "").strip().lower() in (
        "1",
        "true",
        "si",
        "sì",
        "yes",
    )


def modalita_da_ambiente() -> str:
    valore = os.environ.get("VINTED_MODALITA", "auto").strip().lower()
    if valore not in MODALITA_VALIDE:
        raise ValueError(
            f"VINTED_MODALITA '{valore}' non valida. Valori: {', '.join(MODALITA_VALIDE)}"
        )
    return valore


def richiesta_bloccata(stato: int, corpo: str) -> bool:
    """True se la risposta è un blocco o una sfida anti-bot invece del catalogo."""
    if stato in (403, 429, 503):
        return True
    piccolo = len(corpo) < 100_000
    return "captcha-delivery.com" in corpo or (
        piccolo and "datadome" in corpo.lower() and "item-box__overlay" not in corpo
    )


Richiesta = Callable[[str, dict[str, Any]], tuple[int, str]]


def _richiesta_onesta(url: str, parametri: dict[str, Any]) -> tuple[int, str]:
    r = httpx.get(
        url,
        params=parametri,
        headers={"User-Agent": USER_AGENT_ONESTO, "Accept-Language": "it-IT,it;q=0.9"},
        timeout=20,
        follow_redirects=True,
    )
    return r.status_code, r.text


def _richiesta_browser(url: str, parametri: dict[str, Any]) -> tuple[int, str]:
    from curl_cffi import requests as richieste_browser  # import qui: serve solo in questa modalità

    r = richieste_browser.get(url, params=parametri, impersonate="chrome", timeout=20)
    return r.status_code, r.text


class ScaricatoreVinted:
    """Scarica le pagine del catalogo, con pausa tra le richieste e gestione dei blocchi."""

    def __init__(
        self,
        modalita: str = "auto",
        *,
        pausa: tuple[float, float] = (3.0, 5.0),
        onesta: Richiesta = _richiesta_onesta,
        browser: Richiesta = _richiesta_browser,
        attendi: Callable[[float], None] = time.sleep,
        casuale: Callable[[float, float], float] = random.uniform,
    ):
        if modalita not in MODALITA_VALIDE:
            raise ValueError(f"Modalità '{modalita}' non valida")
        self.modalita = modalita
        self.usa_browser = modalita == "browser"
        self.richieste = 0
        self._pausa = pausa
        self._onesta = onesta
        self._browser = browser
        self._attendi = attendi
        self._casuale = casuale

    @property
    def modalita_usata(self) -> str:
        return "browser" if self.usa_browser else "onesta"

    def pagina(self, testo: str, numero: int = 1) -> str:
        parametri: dict[str, Any] = {"search_text": testo, "order": "newest_first"}
        if numero > 1:
            parametri["page"] = numero

        if self.richieste:
            self._attendi(self._casuale(*self._pausa))
        self.richieste += 1

        stato, corpo = (self._browser if self.usa_browser else self._onesta)(
            URL_CATALOGO, parametri
        )
        if richiesta_bloccata(stato, corpo):
            if self.modalita == "auto" and not self.usa_browser:
                log.warning(
                    "Richiesta onesta bloccata da Vinted: riprovo come browser (consentito)"
                )
                self.usa_browser = True
                self._attendi(self._casuale(*self._pausa))
                self.richieste += 1
                stato, corpo = self._browser(URL_CATALOGO, parametri)
            if richiesta_bloccata(stato, corpo):
                raise VintedBloccato(f"Vinted ha bloccato la richiesta (stato {stato})")
        if stato != 200:
            raise VintedBloccato(f"Vinted ha risposto {stato}: mi fermo")
        return corpo


@dataclass
class RisultatoPassata:
    set_codice: str
    ricerca: str
    pagine_lette: int = 0
    visti: int = 0
    nuovi: int = 0
    aggiornati: int = 0
    con_codice: int = 0  # carte singole con un solo codice nel titolo
    abbinamenti: dict[str, int] = field(default_factory=dict)  # esiti di scegli_stampa
    scartati: dict[str, int] = field(default_factory=dict)
    modalita_usata: str = "onesta"
    richieste: int = 0
    fermata_per_blocco: bool = False
    saltata: bool = False  # c'era un blocco recente: non ho nemmeno provato


def _ricerca_per_set(codice_set: str) -> str:
    return f"one piece {re.sub(r'[^a-z0-9]', '', codice_set.lower())}"


def _prezzi_nm(db: Session, carte_id: list[int]) -> dict[int, dict[str, float]]:
    """Per ogni carta, la mediana Near Mint CardTrader per lingua dell'ultimo giorno con dati."""
    if not carte_id:
        return {}
    ultimo = (
        select(PrezzoGiornaliero.carta_id, func.max(PrezzoGiornaliero.data).label("data"))
        .where(PrezzoGiornaliero.carta_id.in_(carte_id))
        .group_by(PrezzoGiornaliero.carta_id)
        .subquery()
    )
    righe = db.scalars(
        select(PrezzoGiornaliero)
        .join(
            ultimo,
            (PrezzoGiornaliero.carta_id == ultimo.c.carta_id)
            & (PrezzoGiornaliero.data == ultimo.c.data),
        )
        .where(PrezzoGiornaliero.condizione == "NM")
        .order_by(PrezzoGiornaliero.n_offerte)  # a parità di lingua vince la riga con più offerte
    )
    prezzi: dict[int, dict[str, float]] = {}
    for r in righe:
        prezzi.setdefault(r.carta_id, {})[r.lingua] = float(r.prezzo_mediana)
    return prezzi


def _stampe_con_codice(db: Session, codice: str, memoria: dict[str, list[Stampa]]) -> list[Stampa]:
    """Le stampe con quel codice, comprese le versioni con lettera finale (OP01-064b)."""
    if codice not in memoria:
        modello = re.compile(rf"^{re.escape(codice)}[a-z]{{0,2}}$", re.IGNORECASE)
        carte = [
            (c, codice_set, nome_set)
            for c, codice_set, nome_set in db.execute(
                select(Carta, SetCarte.codice, SetCarte.nome)
                .join(SetCarte, SetCarte.id == Carta.set_id)
                .where(Carta.codice.ilike(f"{codice}%"))
            )
            if modello.match(c.codice)
        ]
        prezzi = _prezzi_nm(db, [c.id for c, _, _ in carte])
        memoria[codice] = [
            Stampa(
                id=c.id,
                codice=c.codice,
                set_codice=codice_set,
                set_nome=nome_set,
                versione=c.versione,
                rarita=c.rarita,
                prezzi=prezzi.get(c.id, {}),
            )
            for c, codice_set, nome_set in carte
        ]
    return memoria[codice]


def _abbina(
    db: Session, titolo: str, prezzo: Decimal, memoria: dict[str, list[Stampa]]
) -> tuple[Analisi, Scelta | None]:
    """Analisi del titolo e, se è una carta singola con codice, la scelta della stampa."""
    analisi = analizza_titolo(titolo)
    if analisi.scartato_motivo or not analisi.codice:
        return analisi, None
    stampe = _stampe_con_codice(db, analisi.codice, memoria)
    return analisi, scegli_stampa(titolo, analisi.codice, float(prezzo), analisi.lingua, stampe)


def esegui_passata(
    db: Session,
    scaricatore: ScaricatoreVinted,
    codice_set: str,
    *,
    pagine: int = 5,
    ora: datetime | None = None,
    cache: CacheRedis | None = None,
) -> RisultatoPassata:
    """Una passata sul catalogo di un set: legge le pagine più recenti e salva gli annunci."""
    if not abilitato():
        raise VintedSpento("Pilota Vinted spento: imposta VINTED_ABILITATO=true nel file .env")

    ricerca = _ricerca_per_set(codice_set)
    risultato = RisultatoPassata(set_codice=codice_set, ricerca=ricerca)
    if cache is not None and cache.leggi(CHIAVE_BLOCCO) is not None:
        log.warning("Vinted ha bloccato di recente: salto questa passata")
        risultato.saltata = True
        risultato.fermata_per_blocco = True
        return risultato

    ora = ora or datetime.now(UTC)
    gia_visti: set[str] = set()
    memoria_carte: dict[str, list[int]] = {}

    for numero in range(1, pagine + 1):
        try:
            contenuto = scaricatore.pagina(ricerca, numero)
        except VintedBloccato as errore:
            log.warning("%s. Mi fermo e non riprovo per %s ore.", errore, DURATA_BLOCCO // 3600)
            if cache is not None:
                cache.scrivi(CHIAVE_BLOCCO, {"quando": ora.isoformat()}, DURATA_BLOCCO)
            risultato.fermata_per_blocco = True
            break

        nuovi_annunci = [a for a in leggi_pagina(contenuto) if a.id_esterno not in gia_visti]
        if not nuovi_annunci:
            break  # pagina vuota o già vista: i risultati sono finiti
        risultato.pagine_lette += 1
        gia_visti.update(a.id_esterno for a in nuovi_annunci)
        _salva_annunci(db, nuovi_annunci, risultato, memoria_carte, ora)

    risultato.richieste = scaricatore.richieste
    risultato.modalita_usata = scaricatore.modalita_usata
    db.commit()
    return risultato


def _salva_annunci(
    db: Session,
    annunci: list[AnnuncioLetto],
    risultato: RisultatoPassata,
    memoria_carte: dict[str, list[int]],
    ora: datetime,
) -> None:
    esistenti = {
        a.id_esterno: a
        for a in db.scalars(
            select(Annuncio).where(
                Annuncio.piattaforma == PIATTAFORMA,
                Annuncio.id_esterno.in_([a.id_esterno for a in annunci]),
            )
        )
    }
    for letto in annunci:
        risultato.visti += 1
        analisi, scelta = _abbina(db, letto.titolo, letto.prezzo, memoria_carte)
        if analisi.scartato_motivo:
            risultato.scartati[analisi.scartato_motivo] = (
                risultato.scartati.get(analisi.scartato_motivo, 0) + 1
            )
        if scelta is not None:
            risultato.con_codice += 1
            risultato.abbinamenti[scelta.esito] = risultato.abbinamenti.get(scelta.esito, 0) + 1

        campi = {
            "carta_id": scelta.carta_id if scelta else None,
            "abbinamento": scelta.esito if scelta else None,
            "titolo": letto.titolo,
            "url": letto.url,
            "prezzo": letto.prezzo,
            "lingua": analisi.lingua,
            "condizione_originale": letto.condizione,
            "codice_estratto": analisi.codice,
            "scartato_motivo": analisi.scartato_motivo,
            "ultima_vista": ora,
        }
        annuncio = esistenti.get(letto.id_esterno)
        if annuncio is None:
            db.add(
                Annuncio(
                    piattaforma=PIATTAFORMA,
                    id_esterno=letto.id_esterno,
                    stato="in_vendita",
                    valuta="EUR",
                    **campi,
                )
            )
            risultato.nuovi += 1
        else:
            for nome, valore in campi.items():
                setattr(annuncio, nome, valore)
            risultato.aggiornati += 1
    db.flush()


def giochi_set_da_ambiente() -> list[str]:
    """Set da seguire: VINTED_SET separati da virgola (default: op01, il set del pilota)."""
    return [s.strip() for s in os.environ.get("VINTED_SET", "op01").split(",") if s.strip()]


def misure(db: Session) -> dict[str, Any]:
    """Numeri per valutare il pilota: copertura dei codici, rumore, lingue, condizioni."""
    base = Annuncio.piattaforma == PIATTAFORMA
    totale = db.scalar(select(func.count()).select_from(Annuncio).where(base)) or 0

    def conteggi(colonna) -> dict[str, int]:
        righe = db.execute(select(colonna, func.count()).where(base).group_by(colonna)).all()
        return {
            str(k) if k is not None else "(vuoto)": n for k, n in sorted(righe, key=lambda r: -r[1])
        }

    ultima = db.scalar(select(func.max(Annuncio.ultima_vista)).where(base))
    return {
        "annunci_totali": totale,
        "con_codice": db.scalar(
            select(func.count())
            .select_from(Annuncio)
            .where(base, Annuncio.codice_estratto.is_not(None))
        ),
        "abbinati_a_una_carta": db.scalar(
            select(func.count()).select_from(Annuncio).where(base, Annuncio.carta_id.is_not(None))
        ),
        "scartati_per_motivo": conteggi(Annuncio.scartato_motivo),
        "lingue": conteggi(Annuncio.lingua),
        "abbinamento_alla_stampa": conteggi(Annuncio.abbinamento),
        "condizioni_vinted": conteggi(Annuncio.condizione_originale),
        "ultima_passata": ultima.isoformat() if ultima else None,
    }


def esegui_da_ambiente() -> list[RisultatoPassata]:
    """Una passata su ogni set di VINTED_SET, con la configurazione del file .env.

    Si ferma al primo blocco: se Vinted blocca su un set non ha senso insistere sugli altri.
    """
    cache = CacheRedis.da_ambiente()
    scaricatore = ScaricatoreVinted(modalita_da_ambiente())
    pagine = int(os.environ.get("VINTED_PAGINE", "5"))
    risultati: list[RisultatoPassata] = []
    with nuova_sessione() as db:
        for codice in giochi_set_da_ambiente():
            risultato = esegui_passata(db, scaricatore, codice, pagine=pagine, cache=cache)
            risultati.append(risultato)
            if risultato.fermata_per_blocco:
                break
    return risultati


def riclassifica_annunci(db: Session) -> int:
    """Rilegge i titoli già salvati con le regole attuali, senza fare richieste a Vinted.

    Serve quando si migliorano le regole (codici, rumore, lingue). Restituisce quanti annunci
    sono cambiati.
    """
    cambiati = 0
    memoria_carte: dict[str, list[Stampa]] = {}
    for annuncio in db.scalars(select(Annuncio).where(Annuncio.piattaforma == PIATTAFORMA)):
        analisi, scelta = _abbina(db, annuncio.titolo, annuncio.prezzo, memoria_carte)
        nuovi = (
            analisi.codice,
            analisi.lingua,
            analisi.scartato_motivo,
            scelta.carta_id if scelta else None,
            scelta.esito if scelta else None,
        )
        vecchi = (
            annuncio.codice_estratto,
            annuncio.lingua,
            annuncio.scartato_motivo,
            annuncio.carta_id,
            annuncio.abbinamento,
        )
        if nuovi != vecchi:
            (
                annuncio.codice_estratto,
                annuncio.lingua,
                annuncio.scartato_motivo,
                annuncio.carta_id,
                annuncio.abbinamento,
            ) = nuovi
            cambiati += 1
    db.commit()
    return cambiati
