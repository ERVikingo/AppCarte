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
import statistics
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.cache import CacheRedis
from app.db.modelli import (
    TIPO_CARTA,
    Annuncio,
    Carta,
    PrezzoGiornaliero,
    RicercaVinted,
    SetCarte,
)
from app.db.sessione import nuova_sessione
from app.mercato.abbinamento import Analisi, analizza_titolo
from app.mercato.nomi import ALTRO, IndiceNomi
from app.mercato.pagina_vinted import URL_SITO, AnnuncioLetto, leggi_pagina
from app.mercato.salvataggio import e_cambiato, rinfresca_ultima_vista
from app.mercato.stampe import (
    DEDOTTA,
    ESITI_ABBINATI,
    FUORI_GRUPPO,
    NOME_DIVERSO,
    PRESUNTA,
    Scelta,
    Stampa,
    scegli_stampa,
)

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


class ErroreRete(RuntimeError):
    """La richiesta non è arrivata (rete giù, timeout): non è un blocco, si può riprovare."""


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


# FINITO: la pagina non c'è più (404), l'annuncio è stato tolto: venduto o ritirato, non si sa.
# VENDUTO: la pagina c'è ma non si può più comprare (can_buy falso): venduto, o riservato a un
# compratore. Si tiene come vendita: sono le uniche vendite italiane che abbiamo (validazione
# dei prezzi, 30/10/2026).
ATTIVO, VENDUTO, FINITO, IGNOTO = "attivo", "venduto", "finito", "ignoto"
# Nella pagina di un annuncio i dati stanno in un JSON con le virgolette precedute da \
_PUO_ESSERE_COMPRATO = re.compile(r'can_buy\\":(true|false)')


def stato_da_pagina(stato: int, corpo: str) -> str:
    """Cosa dice la pagina di un annuncio: 404 se è stato tolto, can_buy se si può comprare.

    Provato su annunci veri il 30 ottobre 2026. Nel dubbio (pagina cambiata, altri codici di
    risposta) è IGNOTO: un annuncio non si tocca se la pagina non lo dice chiaramente.
    """
    if stato == 404:
        return FINITO
    valori = set(_PUO_ESSERE_COMPRATO.findall(corpo)) if stato == 200 else set()
    if valori == {"false"}:
        return VENDUTO
    return ATTIVO if valori == {"true"} else IGNOTO


Richiesta = Callable[[str, dict[str, Any]], tuple[int, str]]


def _richiesta_onesta(url: str, parametri: dict[str, Any]) -> tuple[int, str]:
    try:
        r = httpx.get(
            url,
            params=parametri,
            headers={"User-Agent": USER_AGENT_ONESTO, "Accept-Language": "it-IT,it;q=0.9"},
            timeout=20,
            follow_redirects=True,
        )
    except httpx.TransportError as errore:
        raise ErroreRete(str(errore)) from errore
    return r.status_code, r.text


def _richiesta_browser(url: str, parametri: dict[str, Any]) -> tuple[int, str]:
    # import qui: serve solo in questa modalità
    from curl_cffi import CurlError
    from curl_cffi import requests as richieste_browser

    try:
        r = richieste_browser.get(url, params=parametri, impersonate="chrome", timeout=20)
    except CurlError as errore:
        raise ErroreRete(str(errore)) from errore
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
        stato, corpo = self._scarica(URL_CATALOGO, parametri)
        if stato != 200:
            raise VintedBloccato(f"Vinted ha risposto {stato}: mi fermo")
        return corpo

    def stato_annuncio(self, url: str) -> str:
        """Apre la pagina di un annuncio: ATTIVO, FINITO (tolto o non più acquistabile) o IGNOTO."""
        stato, corpo = self._scarica(url, {})
        return stato_da_pagina(stato, corpo)

    def _scarica(self, url: str, parametri: dict[str, Any]) -> tuple[int, str]:
        """Una richiesta con la pausa e la gestione dei blocchi. VintedBloccato risale."""
        if self.richieste:
            self._attendi(self._casuale(*self._pausa))
        self.richieste += 1

        stato, corpo = (self._browser if self.usa_browser else self._onesta)(url, parametri)
        if richiesta_bloccata(stato, corpo):
            if self.modalita == "auto" and not self.usa_browser:
                log.warning(
                    "Richiesta onesta bloccata da Vinted: riprovo come browser (consentito)"
                )
                self.usa_browser = True
                self._attendi(self._casuale(*self._pausa))
                self.richieste += 1
                stato, corpo = self._browser(url, parametri)
            if richiesta_bloccata(stato, corpo):
                raise VintedBloccato(f"Vinted ha bloccato la richiesta (stato {stato})")
        return stato, corpo


@dataclass(kw_only=True)
class ConteggiAnnunci:
    """Cosa è successo agli annunci letti: comune alla passata per set e alla scansione."""

    pagine_lette: int = 0
    visti: int = 0
    nuovi: int = 0
    aggiornati: int = 0
    non_salvati: int = 0  # scartati (lotti, gradate...) o senza codice: non servono ai prezzi
    rimossi: int = 0  # annunci di cui non c'è più traccia (venduti o tolti) o ora da scartare
    con_codice: int = 0  # carte singole con un solo codice nel titolo
    abbinamenti: dict[str, int] = field(default_factory=dict)  # esiti di scegli_stampa
    scartati: dict[str, int] = field(default_factory=dict)
    modalita_usata: str = "onesta"
    richieste: int = 0
    fermata_per_blocco: bool = False
    saltata: bool = False  # c'era un blocco recente: non ho nemmeno provato


@dataclass(kw_only=True)
class RisultatoPassata(ConteggiAnnunci):
    set_codice: str
    ricerca: str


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


class MemoriaStampe(dict[str, list[Stampa]]):
    """Le stampe già lette per codice e l'indice dei nomi: si costruiscono una volta per giro."""

    indice: IndiceNomi | None = None


def _stampe_con_codice(db: Session, codice: str, memoria: MemoriaStampe) -> list[Stampa]:
    """Le stampe con quel codice, comprese le versioni con lettera finale (OP01-064b)."""
    if codice not in memoria:
        modello = re.compile(rf"^{re.escape(codice)}[a-z]{{0,2}}$", re.IGNORECASE)
        carte = [
            (c, codice_set, nome_set)
            for c, codice_set, nome_set in db.execute(
                select(Carta, SetCarte.codice, SetCarte.nome)
                .join(SetCarte, SetCarte.id == Carta.set_id)
                .where(Carta.codice.ilike(f"{codice}%"), Carta.tipo == TIPO_CARTA)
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
                nome=c.nome,
            )
            for c, codice_set, nome_set in carte
        ]
    return memoria[codice]


def _abbina(
    db: Session, titolo: str, prezzo: Decimal, memoria: MemoriaStampe
) -> tuple[Analisi, Scelta | None]:
    """Analisi del titolo e, se è una carta singola con codice, la scelta della stampa."""
    analisi = analizza_titolo(titolo)
    if analisi.scartato_motivo or not analisi.codice:
        return analisi, None
    stampe = _stampe_con_codice(db, analisi.codice, memoria)
    scelta = scegli_stampa(titolo, analisi.codice, float(prezzo), analisi.lingua, stampe)
    # Una stampa scelta senza indizi (presunta o dedotta) non regge se il titolo nomina un
    # altro personaggio: il codice è probabilmente sbagliato o è un'altra carta
    if scelta.esito in (PRESUNTA, DEDOTTA) and scelta.stampa and scelta.stampa.nome:
        if memoria.indice is None:
            memoria.indice = IndiceNomi(
                db.scalars(select(Carta.nome).where(Carta.tipo == TIPO_CARTA).distinct())
            )
        if memoria.indice.nome_nel_titolo(titolo, scelta.stampa.nome) == ALTRO:
            scelta = Scelta(NOME_DIVERSO, scelta.stampa, scelta.candidate)
    return analisi, scelta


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
    memoria_carte = MemoriaStampe()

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
    controlla_gruppi(db)
    db.commit()
    return risultato


def _salva_annunci(
    db: Session,
    annunci: list[AnnuncioLetto],
    risultato: ConteggiAnnunci,
    memoria_carte: MemoriaStampe,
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
    invariati: list[int] = []
    for letto in annunci:
        risultato.visti += 1
        analisi, scelta = _abbina(db, letto.titolo, letto.prezzo, memoria_carte)
        if analisi.scartato_motivo:
            risultato.scartati[analisi.scartato_motivo] = (
                risultato.scartati.get(analisi.scartato_motivo, 0) + 1
            )
        if scelta is None:
            # Scartato o senza codice: non serve a nessun prezzo, quindi non si tiene
            risultato.non_salvati += 1
            gia_salvato = esistenti.get(letto.id_esterno)
            if gia_salvato is not None:
                db.delete(gia_salvato)
                risultato.rimossi += 1
            continue
        risultato.con_codice += 1
        risultato.abbinamenti[scelta.esito] = risultato.abbinamenti.get(scelta.esito, 0) + 1

        campi = {
            "carta_id": scelta.carta_id,
            "abbinamento": scelta.esito,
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
            if annuncio.stato == "venduto":
                # Era riservato e la vendita è saltata: è di nuovo in vendita.
                annuncio.stato, annuncio.data_evento = "in_vendita", None
            if e_cambiato(annuncio, campi):
                for nome, valore in campi.items():
                    setattr(annuncio, nome, valore)
            else:
                invariati.append(annuncio.id)
            risultato.aggiornati += 1
    db.flush()
    rinfresca_ultima_vista(db, invariati, ora)


# ---- Scansione per codice: ogni carta del catalogo, non solo i set ----
#
# La passata per set ("one piece op05") vede solo gli annunci più recenti, e solo quelli che
# scrivono il set nel titolo. La scansione cerca ogni codice ("one piece OP05-119") e legge tutte
# le sue pagine, una volta sola per tutto il catalogo: prima i codici mai cercati (dal più caro),
# poi quelli cercati da più tempo. Se si interrompe, rilanciandola riparte da dove era arrivata.
#
# Finito il giro si controllano gli annunci che non sono più comparsi. Non basta non vederli per
# cancellarli: su 25 annunci così, il 30 ottobre 2026, 6 erano ancora in vendita (titoli scritti
# in modo che la ricerca non li trova, come "op 7-005"). Si apre la loro pagina e decide quella.

PAGINE_PER_CODICE = 8  # le ricerche più lunghe provate finiscono a pagina 5
ORE_PRIMA_DI_RIFARE = 20  # meno di un giorno: il giro di ieri non blocca quello di oggi
VERIFICHE_PER_GIRO = 2000  # pagine di annunci aperte dopo il giro: circa 2 ore e mezza
ERRORI_DI_FILA_MASSIMI = 10  # tanti errori di rete di fila: la connessione è giù, inutile insistere
LOG_OGNI_CODICI = 100
# Vinted mostra circa 96 annunci a pagina: una pagina più corta è l'ultima
ANNUNCI_PAGINA_PIENA = 90
_CODICE_CERCABILE = re.compile(r"^((OP|EB|PRB|ST)\d{2}-\d{3}|P-\d{3})", re.IGNORECASE)


@dataclass(kw_only=True)
class RisultatoScansione(ConteggiAnnunci):
    codici_cercati: int = 0
    codici_in_coda: int = 0  # ancora da cercare (o da rifare) dopo questo giro
    ultimo_codice: str | None = None
    verificati: int = 0  # pagine di annunci aperte dopo il giro
    ancora_attivi: int = 0  # non comparivano nelle ricerche ma sono ancora in vendita
    venduti: int = 0  # non più acquistabili: tenuti come vendite
    da_verificare: int = 0  # rimasti per il prossimo giro
    fermata_per_rete: bool = False


def ricerca_per_codice(codice: str) -> str:
    return f"one piece {codice}"


def codici_del_catalogo(db: Session) -> dict[str, float]:
    """Ogni codice cercabile del catalogo con il prezzo NM più alto tra le sue stampe.

    Il prezzo serve solo a decidere l'ordine: prima le carte che valgono di più.
    """
    righe = db.execute(select(Carta.id, Carta.codice).where(Carta.tipo == TIPO_CARTA)).all()
    prezzi = _prezzi_nm(db, [id_ for id_, _ in righe])
    codici: dict[str, float] = {}
    for id_, codice in righe:
        trovato = _CODICE_CERCABILE.match(codice or "")
        if not trovato:
            continue
        base = trovato.group(1).upper()
        valore = max(prezzi.get(id_, {}).values(), default=0.0)
        codici[base] = max(codici.get(base, 0.0), valore)
    return codici


def _con_fuso(quando: datetime) -> datetime:
    return quando.replace(tzinfo=quando.tzinfo or UTC)


def coda_codici(db: Session, ora: datetime, ore: int = ORE_PRIMA_DI_RIFARE) -> list[str]:
    """I codici da cercare, in ordine: mai cercati (dal più caro), poi i più vecchi."""
    catalogo = codici_del_catalogo(db)
    ultime = {r.codice: _con_fuso(r.ultima_ricerca) for r in db.scalars(select(RicercaVinted))}
    limite = ora - timedelta(hours=ore)
    mai = sorted((c for c in catalogo if c not in ultime), key=lambda c: (-catalogo[c], c))
    vecchi = sorted(
        (c for c in catalogo if c in ultime and ultime[c] <= limite), key=lambda c: ultime[c]
    )
    return mai + vecchi


def _cerca_codice(
    db: Session,
    scaricatore: ScaricatoreVinted,
    codice: str,
    risultato: RisultatoScansione,
    memoria_carte: MemoriaStampe,
    pagine: int,
    ora: datetime,
) -> None:
    """Fino a `pagine` pagine per un codice; si ferma prima se i risultati finiscono."""
    ricerca = ricerca_per_codice(codice)
    gia_visti: set[str] = set()
    pagine_lette = visti = 0
    for numero in range(1, pagine + 1):
        letti = leggi_pagina(scaricatore.pagina(ricerca, numero))  # VintedBloccato risale
        nuovi = [a for a in letti if a.id_esterno not in gia_visti]
        if not nuovi:
            break
        pagine_lette += 1
        visti += len(nuovi)
        gia_visti.update(a.id_esterno for a in nuovi)
        _salva_annunci(db, nuovi, risultato, memoria_carte, ora)
        if len(letti) < ANNUNCI_PAGINA_PIENA:
            break  # pagina corta: era l'ultima

    ricerca_salvata = db.get(RicercaVinted, codice)
    if ricerca_salvata is None:
        ricerca_salvata = RicercaVinted(codice=codice)
        db.add(ricerca_salvata)
    ricerca_salvata.ultima_ricerca = ora
    ricerca_salvata.pagine_lette = pagine_lette
    ricerca_salvata.annunci_visti = visti
    risultato.pagine_lette += pagine_lette
    risultato.codici_cercati += 1
    risultato.ultimo_codice = codice


def esegui_scansione(
    db: Session,
    scaricatore: ScaricatoreVinted,
    *,
    quanti: int | None = None,
    pagine: int = PAGINE_PER_CODICE,
    verifiche: int = VERIFICHE_PER_GIRO,
    ora: datetime | None = None,
    cache: CacheRedis | None = None,
    adesso: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> RisultatoScansione:
    """Un giro della scansione: tutti i codici da cercare (o i primi `quanti`), poi il controllo
    degli annunci non più visti. Salva dopo ogni codice: se Vinted blocca a metà, il lavoro fatto
    resta e rilanciandola riparte dal codice successivo. Un errore di rete non ferma il giro: quel
    codice si riprova in fondo, una volta sola."""
    if not abilitato():
        raise VintedSpento("Pilota Vinted spento: imposta VINTED_ABILITATO=true nel file .env")

    risultato = RisultatoScansione()
    if cache is not None and cache.leggi(CHIAVE_BLOCCO) is not None:
        log.warning("Vinted ha bloccato di recente: salto questo giro")
        risultato.saltata = risultato.fermata_per_blocco = True
        return risultato

    inizio = ora or adesso()
    coda = coda_codici(db, inizio)
    memoria_carte = MemoriaStampe()
    da_fare = deque(coda[:quanti])
    riprovati: set[str] = set()
    errori_di_fila = 0

    def _ferma_per_blocco(errore: VintedBloccato) -> None:
        log.warning("%s. Mi fermo e non riprovo per %s ore.", errore, DURATA_BLOCCO // 3600)
        db.rollback()  # il codice a metà si rifà al prossimo giro
        if cache is not None:
            cache.scrivi(CHIAVE_BLOCCO, {"quando": inizio.isoformat()}, DURATA_BLOCCO)
        risultato.fermata_per_blocco = True

    while da_fare:
        codice = da_fare.popleft()
        try:
            _cerca_codice(
                db, scaricatore, codice, risultato, memoria_carte, pagine, ora or adesso()
            )
            db.commit()
        except VintedBloccato as errore:
            _ferma_per_blocco(errore)
            break
        except (ErroreRete, OperationalError) as errore:
            log.warning("Errore di rete su %s: %s", codice, errore)
            db.rollback()
            errori_di_fila += 1
            if errori_di_fila >= ERRORI_DI_FILA_MASSIMI:
                log.warning("%s errori di rete di fila: mi fermo.", errori_di_fila)
                risultato.fermata_per_rete = True
                break
            if codice not in riprovati:
                riprovati.add(codice)
                da_fare.append(codice)
            continue
        errori_di_fila = 0
        if risultato.codici_cercati % LOG_OGNI_CODICI == 0:
            log.info(
                "%s codici fatti, %s da fare: %s annunci visti, %s nuovi",
                risultato.codici_cercati,
                len(da_fare),
                risultato.visti,
                risultato.nuovi,
            )

    controlla_gruppi(db)
    db.commit()
    risultato.codici_in_coda = len(coda) - risultato.codici_cercati

    # Solo a giro finito: prima, "non visto" vuol dire soltanto "non ancora cercato"
    if risultato.codici_in_coda == 0 and not risultato.fermata_per_rete:
        try:
            _verifica_non_visti(db, scaricatore, risultato, verifiche, ora or adesso())
        except VintedBloccato as errore:
            _ferma_per_blocco(errore)
        except (ErroreRete, OperationalError) as errore:
            log.warning("Errore di rete nel controllo degli annunci: %s", errore)
            db.rollback()
            risultato.fermata_per_rete = True

    risultato.richieste = scaricatore.richieste
    risultato.modalita_usata = scaricatore.modalita_usata
    return risultato


def annunci_non_visti(db: Session) -> list[tuple[int, str]]:
    """(id, link) degli annunci non più comparsi nell'ultimo giro, dal più vecchio.

    Il giro è iniziato con la ricerca più vecchia tra quelle dei codici del catalogo: un annuncio
    visto prima di allora non è comparso in nessuna ricerca del giro.
    """
    catalogo = codici_del_catalogo(db)
    ricerche = [r.ultima_ricerca for r in db.scalars(select(RicercaVinted)) if r.codice in catalogo]
    if not ricerche:
        return []
    inizio_giro = min(_con_fuso(q) for q in ricerche)
    return [
        (id_, url)
        for id_, url in db.execute(
            select(Annuncio.id, Annuncio.url)
            .where(
                Annuncio.piattaforma == PIATTAFORMA,
                Annuncio.stato == "in_vendita",  # i venduti non si ricontrollano
                Annuncio.ultima_vista < inizio_giro,
                Annuncio.scartato_motivo.is_(None),
                Annuncio.abbinamento.is_not(None),
            )
            .order_by(Annuncio.ultima_vista)
        )
    ]


def _verifica_non_visti(
    db: Session,
    scaricatore: ScaricatoreVinted,
    risultato: RisultatoScansione,
    massimo: int,
    ora: datetime,
) -> None:
    """Apre la pagina degli annunci non più visti. Quelli non più acquistabili restano come
    vendite (stato "venduto", con la data), quelli tolti si cancellano. Quelli ancora in vendita
    si segnano visti e tornano in fondo alla fila; ciò che resta si fa al giro dopo."""
    candidati = annunci_non_visti(db)
    risultato.da_verificare = len(candidati)
    for id_, url in candidati[:massimo]:
        esito = scaricatore.stato_annuncio(url)
        if esito == VENDUTO:
            db.execute(
                update(Annuncio)
                .where(Annuncio.id == id_)
                .values(stato="venduto", data_evento=ora)
                .execution_options(synchronize_session=False)
            )
            risultato.venduti += 1
        elif esito == FINITO:
            db.execute(delete(Annuncio).where(Annuncio.id == id_))
            risultato.rimossi += 1
        elif esito == ATTIVO:
            rinfresca_ultima_vista(db, [id_], ora)
            risultato.ancora_attivi += 1
        db.commit()
        risultato.verificati += 1
        risultato.da_verificare -= 1


def stato_scansione(db: Session, ora: datetime | None = None) -> dict[str, Any]:
    """Quanta parte del catalogo è stata cercata, per i messaggi e le misure."""
    ora = ora or datetime.now(UTC)
    catalogo = codici_del_catalogo(db)
    cercati = set(db.scalars(select(RicercaVinted.codice)))
    ultima = db.scalar(select(func.max(RicercaVinted.ultima_ricerca)))
    return {
        "codici_nel_catalogo": len(catalogo),
        "codici_cercati": len(cercati & catalogo.keys()),
        "codici_mai_cercati": len(catalogo.keys() - cercati),
        "codici_da_cercare_ora": len(coda_codici(db, ora)),
        "ultima_ricerca": ultima.isoformat() if ultima else None,
    }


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
        "stati": conteggi(Annuncio.stato),  # quanti in vendita e quanti venduti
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


def riclassifica_annunci(db: Session, piattaforma: str = PIATTAFORMA) -> int:
    """Rilegge i titoli già salvati con le regole attuali, senza fare richieste (Vinted o eBay).

    Serve quando si migliorano le regole (codici, rumore, lingue). Restituisce quanti annunci
    sono cambiati.
    """
    memoria_carte = MemoriaStampe()
    annunci = db.scalars(select(Annuncio).where(Annuncio.piattaforma == piattaforma)).all()

    def campi(a: Annuncio) -> tuple:
        return (a.codice_estratto, a.lingua, a.scartato_motivo, a.carta_id, a.abbinamento)

    prima = {a.id: campi(a) for a in annunci}
    for annuncio in annunci:
        analisi, scelta = _abbina(db, annuncio.titolo, annuncio.prezzo, memoria_carte)
        (
            annuncio.codice_estratto,
            annuncio.lingua,
            annuncio.scartato_motivo,
            annuncio.carta_id,
            annuncio.abbinamento,
        ) = (
            analisi.codice,
            analisi.lingua,
            analisi.scartato_motivo,
            scelta.carta_id if scelta else None,
            scelta.esito if scelta else None,
        )
    db.flush()
    controlla_gruppi(db)  # si confrontano i prezzi solo dopo aver riassegnato tutti
    cambiati = sum(1 for a in annunci if campi(a) != prima[a.id])
    db.commit()
    return cambiati


# ---- Coerenza dei prezzi dentro una stampa ----
#
# Il controllo su CardTrader dice se un prezzo è possibile per una stampa. Questo guarda gli
# altri annunci Vinted della stessa stampa: se 20 annunci di una base stanno tra 1 e 5 € e uno
# chiede 250 €, quello è quasi sempre un'altra stampa (o una gradata non dichiarata). Non è un
# ragionamento circolare: il confronto è tra annunci Vinted, non con il prezzo CardTrader.

ALTRI_ANNUNCI_MINIMI = 4  # servono almeno 4 altri annunci per dire che uno è fuori dal gruppo
VOLTE_FUORI_GRUPPO = 4  # 4 volte sopra o sotto la mediana degli altri
DISTANZA_MINIMA = 10.0  # e almeno 10 € di differenza: tra 1 € e 5 € per una base non c'è nulla


def _fuori_dal_gruppo(prezzo: float, altri: list[float]) -> bool:
    mediana = statistics.median(altri)
    troppo_alto = prezzo > mediana * VOLTE_FUORI_GRUPPO and prezzo - mediana >= DISTANZA_MINIMA
    troppo_basso = prezzo < mediana / VOLTE_FUORI_GRUPPO and mediana - prezzo >= DISTANZA_MINIMA
    return troppo_alto or troppo_basso


def controlla_gruppi(
    db: Session, carte_id: set[int] | None = None, piattaforma: str = PIATTAFORMA
) -> int:
    """Toglie dalle stampe gli annunci con un prezzo lontanissimo dagli altri della stessa
    stampa (esito FUORI_GRUPPO). Restituisce quanti ne ha tolti. Vale per una piattaforma alla
    volta: gli annunci di Vinted e di eBay non si confrontano tra loro."""
    filtro = [
        Annuncio.piattaforma == piattaforma,
        Annuncio.stato == "in_vendita",
        Annuncio.scartato_motivo.is_(None),
        Annuncio.carta_id.is_not(None),
        Annuncio.abbinamento.in_(ESITI_ABBINATI),
    ]
    if carte_id is not None:
        filtro.append(Annuncio.carta_id.in_(carte_id))
    gruppi: dict[int, list[Annuncio]] = {}
    for annuncio in db.scalars(select(Annuncio).where(*filtro)):
        gruppi.setdefault(annuncio.carta_id, []).append(annuncio)

    tolti = 0
    for gruppo in gruppi.values():
        if len(gruppo) <= ALTRI_ANNUNCI_MINIMI:
            continue
        prezzi = [float(a.prezzo) for a in gruppo]
        fuori = [
            a
            for i, a in enumerate(gruppo)
            if _fuori_dal_gruppo(prezzi[i], prezzi[:i] + prezzi[i + 1 :])
        ]
        for annuncio in fuori:
            annuncio.carta_id, annuncio.abbinamento = None, FUORI_GRUPPO
        tolti += len(fuori)
    db.flush()
    return tolti
