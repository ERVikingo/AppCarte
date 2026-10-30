"""Raccolta degli annunci ATTIVI di eBay.it con l'API ufficiale Browse.

È un canale lecito: l'API Browse è pensata per leggere gli annunci, con chiavi nostre e un limite di
chiamate (circa 5.000 al giorno). Non dà le vendite concluse (quelle sono riservate ai partner):
vedi docs/studio-fattibilita-ebay-vinted.md. Per questo si salvano solo annunci `in_vendita`, a
prezzo fisso (le aste non hanno un prezzo richiesto).

Cosa fa:
- ottiene un token dell'applicazione (OAuth "client credentials") con EBAY_CLIENT_ID e
  EBAY_CLIENT_SECRET del file .env, e lo riusa finché vale;
- cerca sul marketplace EBAY_IT, un codice carta alla volta ("one piece OP01-051"), con i filtri
  Italia: spedizione verso l'Italia, oggetto in Italia, prezzi in euro;
- rispetta una pausa tra le richieste, riprova con calma se eBay risponde 429 o 5xx e si ferma da
  solo quando ha usato le chiamate del giorno (EBAY_CHIAMATE_AL_GIORNO);
- salva titolo, prezzo, spedizione, condizione, data e link. Niente nomi dei venditori né foto;
- abbina ogni annuncio alla stampa giusta con le stesse regole di Vinted (app/mercato/stampe.py).

Le chiavi non vengono mai stampate né registrate nei log.
"""

import base64
import logging
import os
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import chiavi_ebay, ebay_sandbox
from app.db.modelli import Annuncio, RicercaEbay
from app.db.sessione import nuova_sessione
from app.limite import Contatori, contatori_predefiniti
from app.mercato.abbinamento import estrai_codici
from app.mercato.salvataggio import e_cambiato, rimuovi_spariti, rinfresca_ultima_vista
from app.mercato.vinted import (
    MemoriaStampe,
    _abbina,
    codici_del_catalogo,
    controlla_gruppi,
)

log = logging.getLogger(__name__)

PIATTAFORMA = "ebay_it"
MARKETPLACE = "EBAY_IT"
URL_TOKEN = "https://api.ebay.com/identity/v1/oauth2/token"
URL_RICERCA = "https://api.ebay.com/buy/browse/v1/item_summary/search"
# Sandbox: server di prova di eBay, con le sue chiavi (App ID con "SBX") e pochissimi dati finti
URL_TOKEN_SANDBOX = "https://api.sandbox.ebay.com/identity/v1/oauth2/token"
URL_RICERCA_SANDBOX = "https://api.sandbox.ebay.com/buy/browse/v1/item_summary/search"
SCOPE = "https://api.ebay.com/oauth/api_scope"

ANNUNCI_PER_PAGINA = 200  # il massimo di eBay
PAGINE_PER_CODICE = 2  # un codice ha di rado più di 200 annunci
CODICI_PER_GIRO = 1000
GIORNI_PRIMA_DI_RIFARE = 2
CHIAMATE_AL_GIORNO = 2500  # ben sotto il limite iniziale di eBay (5.000)

# Solo prezzo fisso, spedizione verso l'Italia, oggetto che si trova in Italia, prezzo in euro.
FILTRI_ITALIA = (
    "buyingOptions:{FIXED_PRICE},deliveryCountry:IT,itemLocationCountry:IT,priceCurrency:EUR"
)

# Motivi per cui un annuncio letto non si salva
SCARTO_ESTERO = "estero"
SCARTO_VALUTA = "valuta_non_euro"
SCARTO_SENZA_PREZZO = "senza_prezzo"
SCARTO_ASTA = "asta"
SCARTO_ALTRO_CODICE = "altro_codice"


class ErroreEbay(RuntimeError):
    """Errore nella chiamata a eBay. Il messaggio non contiene mai le chiavi né il token."""


class EbaySpento(RuntimeError):
    """Mancano EBAY_CLIENT_ID ed EBAY_CLIENT_SECRET nel file .env."""


class LimiteChiamate(RuntimeError):
    """Le chiamate di oggi sono finite: si riprende domani."""


def numero_chiamate_al_giorno() -> int:
    try:
        return max(1, int(os.environ.get("EBAY_CHIAMATE_AL_GIORNO", CHIAMATE_AL_GIORNO)))
    except ValueError:
        return CHIAMATE_AL_GIORNO


class ClienteEbay:
    """Client per l'API Browse di eBay: token, ricerca, pausa, nuovi tentativi e budget."""

    def __init__(
        self,
        id_app: str,
        segreto: str,
        *,
        http: httpx.Client | None = None,
        pausa_minima: float = 0.25,
        max_tentativi: int = 4,
        attendi: Callable[[float], None] = time.sleep,
        orologio: Callable[[], float] = time.monotonic,
        contatori: Contatori | None = None,
        chiamate_al_giorno: int | None = None,
        oggi: Callable[[], date] = date.today,
        sandbox: bool = False,
    ):
        self._url_token = URL_TOKEN_SANDBOX if sandbox else URL_TOKEN
        self._url_ricerca = URL_RICERCA_SANDBOX if sandbox else URL_RICERCA
        self._sandbox = sandbox
        self._credenziali = base64.b64encode(f"{id_app}:{segreto}".encode()).decode()
        self._http = http or httpx.Client(timeout=30)
        self._pausa_minima = pausa_minima
        self._max_tentativi = max_tentativi
        self._attendi = attendi
        self._orologio = orologio
        self._contatori = contatori if contatori is not None else contatori_predefiniti()
        self._limite = chiamate_al_giorno or numero_chiamate_al_giorno()
        self._oggi = oggi
        self._token: str | None = None
        self._token_scade = 0.0
        self._ultima_richiesta = 0.0
        self.chiamate = 0  # ricerche fatte da questo client

    def __repr__(self) -> str:
        ambiente = "sandbox" if self._sandbox else "produzione"
        return f"ClienteEbay(marketplace={MARKETPLACE!r}, ambiente={ambiente!r})"

    @classmethod
    def da_ambiente(cls, **opzioni: Any) -> "ClienteEbay":
        chiavi = chiavi_ebay()
        if chiavi is None:
            raise EbaySpento("Mancano EBAY_CLIENT_ID e EBAY_CLIENT_SECRET nel file .env")
        sandbox = ebay_sandbox()
        if ("-SBX-" in chiavi[0].upper()) != sandbox:
            raise EbaySpento(
                "Le chiavi sono "
                + ("di Sandbox" if not sandbox else "di produzione")
                + " ma EBAY_AMBIENTE nel file .env dice "
                + ("sandbox" if sandbox else "produzione (o manca)")
                + ": allinea le due cose."
            )
        return cls(*chiavi, sandbox=sandbox, **opzioni)

    def chiudi(self) -> None:
        self._http.close()

    def __enter__(self) -> "ClienteEbay":
        return self

    def __exit__(self, *_: object) -> None:
        self.chiudi()

    # -- budget ------------------------------------------------------------------------------

    def _chiave_budget(self) -> str:
        return f"ebay:chiamate:{self._oggi().isoformat()}"

    def chiamate_di_oggi(self) -> int:
        return self._contatori.conta(self._chiave_budget())[0]

    def chiamate_rimaste(self) -> int:
        return max(self._limite - self.chiamate_di_oggi(), 0)

    # -- token -------------------------------------------------------------------------------

    def _pausa(self) -> None:
        trascorso = self._orologio() - self._ultima_richiesta
        if trascorso < self._pausa_minima:
            self._attendi(self._pausa_minima - trascorso)
        self._ultima_richiesta = self._orologio()

    def _ottieni_token(self) -> str:
        if self._token and self._orologio() < self._token_scade:
            return self._token
        try:
            risposta = self._http.post(
                self._url_token,
                headers={
                    "Authorization": f"Basic {self._credenziali}",
                    "Content-Type": "application/x-www-form-urlencoded",
                },
                data={"grant_type": "client_credentials", "scope": SCOPE},
            )
        except httpx.HTTPError as errore:
            raise ErroreEbay(
                f"eBay non raggiungibile per il token ({type(errore).__name__})"
            ) from None
        if risposta.status_code in (400, 401):
            raise ErroreEbay(
                "eBay ha rifiutato le chiavi (EBAY_CLIENT_ID / EBAY_CLIENT_SECRET): "
                "controllale nel file .env e che siano le chiavi di produzione"
            )
        if risposta.status_code != 200:
            raise ErroreEbay(f"Token eBay non ottenuto (HTTP {risposta.status_code})")
        try:
            dati = risposta.json()
            self._token = str(dati["access_token"])
            durata = int(dati.get("expires_in", 7200))
        except (ValueError, KeyError, TypeError):
            raise ErroreEbay("Risposta di eBay sul token non leggibile") from None
        # Si rinnova un minuto prima della scadenza
        self._token_scade = self._orologio() + max(durata - 60, 0)
        return self._token

    # -- ricerca -----------------------------------------------------------------------------

    def cerca(self, testo: str, offset: int = 0) -> dict[str, Any]:
        """Una pagina di risultati per `testo` sul marketplace italiano, con i filtri Italia."""
        parametri = {
            "q": testo,
            "limit": str(ANNUNCI_PER_PAGINA),
            "offset": str(offset),
            "filter": FILTRI_ITALIA,
        }
        rinnovato = False
        for tentativo in range(1, self._max_tentativi + 1):
            if self.chiamate_rimaste() <= 0:
                raise LimiteChiamate(
                    f"Chiamate eBay di oggi finite (limite {self._limite}): si riprende domani"
                )
            token = self._ottieni_token()
            self._pausa()
            self._contatori.aggiungi(self._chiave_budget(), 2 * 24 * 3600)
            self.chiamate += 1
            try:
                risposta = self._http.get(
                    self._url_ricerca,
                    params=parametri,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "X-EBAY-C-MARKETPLACE-ID": MARKETPLACE,
                        "Accept": "application/json",
                    },
                )
            except httpx.HTTPError as errore:
                if tentativo == self._max_tentativi:
                    raise ErroreEbay(f"eBay non raggiungibile ({type(errore).__name__})") from None
                self._attendi(2**tentativo)
                continue
            if risposta.status_code == 200:
                try:
                    return risposta.json()
                except ValueError:
                    raise ErroreEbay("Risposta di eBay non leggibile") from None
            if risposta.status_code == 401 and not rinnovato:
                # Token scaduto prima del previsto: se ne chiede uno nuovo e si riprova una volta
                self._token = None
                rinnovato = True
                continue
            if risposta.status_code == 429 or risposta.status_code >= 500:
                if tentativo == self._max_tentativi:
                    raise ErroreEbay(f"eBay risponde {risposta.status_code}: troppe richieste?")
                attesa = _secondi_di_attesa(risposta, 2**tentativo)
                log.warning("eBay risponde %s: aspetto %.0f secondi", risposta.status_code, attesa)
                self._attendi(attesa)
                continue
            raise ErroreEbay(f"eBay ha risposto {risposta.status_code} alla ricerca")
        raise ErroreEbay("Ricerca eBay non riuscita")  # pragma: no cover


def _secondi_di_attesa(risposta: httpx.Response, predefinita: float) -> float:
    try:
        return min(float(risposta.headers.get("Retry-After", predefinita)), 300.0)
    except ValueError:
        return predefinita


# ---- Lettura degli annunci -------------------------------------------------------------------


@dataclass(frozen=True)
class AnnuncioEbay:
    id_esterno: str
    titolo: str
    url: str
    prezzo: Decimal
    spedizione: Decimal | None
    condizione: str | None
    creato_il: datetime | None


def _decimale(valore: Any) -> Decimal | None:
    try:
        numero = Decimal(str(valore))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return numero if numero.is_finite() and numero >= 0 else None


def _data(testo: Any) -> datetime | None:
    if not isinstance(testo, str):
        return None
    try:
        data = datetime.fromisoformat(testo.replace("Z", "+00:00"))
    except ValueError:
        return None
    return data if data.tzinfo else data.replace(tzinfo=UTC)


def _spedizione(riga: dict[str, Any]) -> Decimal | None:
    """La spedizione meno cara indicata dall'annuncio (0 se gratuita), None se non la dice."""
    costi = []
    for opzione in riga.get("shippingOptions") or []:
        costo = opzione.get("shippingCost") or {}
        if costo.get("currency", "EUR") != "EUR":
            continue
        valore = _decimale(costo.get("value"))
        if valore is not None:
            costi.append(valore)
    return min(costi) if costi else None


def leggi_annuncio(riga: dict[str, Any]) -> tuple[AnnuncioEbay | None, str | None]:
    """Un elemento di `itemSummaries` -> (annuncio, None) oppure (None, motivo dello scarto).

    Non si tiene nient'altro che il necessario: del venditore e delle foto non si salva niente.
    """
    prezzo_eb = riga.get("price") or {}
    if prezzo_eb.get("currency") != "EUR":
        return None, SCARTO_VALUTA
    prezzo = _decimale(prezzo_eb.get("value"))
    if prezzo is None or prezzo == 0:
        return None, SCARTO_SENZA_PREZZO
    opzioni = riga.get("buyingOptions")
    if opzioni is not None and "FIXED_PRICE" not in opzioni:
        return None, SCARTO_ASTA
    paese = (riga.get("itemLocation") or {}).get("country")
    if paese is not None and str(paese).upper() != "IT":
        return None, SCARTO_ESTERO
    id_esterno = str(riga.get("itemId") or "")
    titolo = str(riga.get("title") or "").strip()
    if not id_esterno or not titolo:
        return None, SCARTO_SENZA_PREZZO
    # L'indirizzo senza la coda di parametri di tracciamento (?hash=...&_skw=...)
    url = str(riga.get("itemWebUrl") or "").split("?")[0]
    condizione = riga.get("condition")
    return (
        AnnuncioEbay(
            id_esterno=id_esterno[:100],
            titolo=titolo,
            url=url,
            prezzo=prezzo,
            spedizione=_spedizione(riga),
            condizione=str(condizione)[:100] if condizione else None,
            creato_il=_data(riga.get("itemCreationDate")),
        ),
        None,
    )


# ---- Salvataggio -----------------------------------------------------------------------------


@dataclass(kw_only=True)
class RisultatoEbay:
    codici_cercati: int = 0
    codici_in_coda: int = 0  # ancora da cercare (o da rifare) dopo questo giro
    ultimo_codice: str | None = None
    chiamate: int = 0
    visti: int = 0  # annunci letti da eBay
    nuovi: int = 0
    aggiornati: int = 0
    non_salvati: int = 0  # scartati (lotti, gradate...) o senza codice: non servono ai prezzi
    rimossi: int = 0  # annunci di cui non c'è più traccia (venduti o tolti) o ora da scartare
    con_codice: int = 0  # carte singole con un solo codice nel titolo
    abbinamenti: dict[str, int] = field(default_factory=dict)  # esiti di scegli_stampa
    scartati: dict[str, int] = field(default_factory=dict)  # motivo -> quanti
    fermata_per_limite: bool = False


def _conta(contatore: dict[str, int], chiave: str) -> None:
    contatore[chiave] = contatore.get(chiave, 0) + 1


def _base(codice: str) -> str:
    """OP01-064b -> OP01-064: le lettere finali indicano la stampa, il titolo spesso non le ha."""
    return re.sub(r"[A-Za-z]+$", "", codice).upper()


def _parla_del_codice(titolo: str, codice: str) -> bool:
    return any(_base(c) == codice.upper() for c in estrai_codici(titolo))


def _salva(
    db: Session,
    annunci: list[AnnuncioEbay],
    codice: str,
    risultato: RisultatoEbay,
    memoria: MemoriaStampe,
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
        # La ricerca testuale porta anche altro: si tiene solo ciò che nomina il codice cercato
        if not _parla_del_codice(letto.titolo, codice):
            _conta(risultato.scartati, SCARTO_ALTRO_CODICE)
            continue
        analisi, scelta = _abbina(db, letto.titolo, letto.prezzo, memoria)
        if analisi.scartato_motivo:
            _conta(risultato.scartati, analisi.scartato_motivo)
        if scelta is None:
            # Scartato o senza codice: non serve a nessun prezzo, quindi non si tiene
            risultato.non_salvati += 1
            gia_salvato = esistenti.get(letto.id_esterno)
            if gia_salvato is not None:
                db.delete(gia_salvato)
                risultato.rimossi += 1
            continue
        risultato.con_codice += 1
        _conta(risultato.abbinamenti, scelta.esito)
        campi = {
            "carta_id": scelta.carta_id,
            "abbinamento": scelta.esito,
            "titolo": letto.titolo,
            "url": letto.url,
            "prezzo": letto.prezzo,
            "spedizione": letto.spedizione,
            "lingua": analisi.lingua,
            "condizione_originale": letto.condizione,
            "codice_estratto": analisi.codice,
            "scartato_motivo": analisi.scartato_motivo,
            "data_evento": letto.creato_il,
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
            if e_cambiato(annuncio, campi) or annuncio.stato != "in_vendita":
                for nome, valore in campi.items():
                    setattr(annuncio, nome, valore)
                annuncio.stato = "in_vendita"
            else:
                invariati.append(annuncio.id)
            risultato.aggiornati += 1
    db.flush()
    rinfresca_ultima_vista(db, invariati, ora)


def ricerca_per_codice(codice: str) -> str:
    return f"one piece {codice}"


def cerca_codice(
    db: Session,
    cliente: ClienteEbay,
    codice: str,
    risultato: RisultatoEbay,
    memoria: MemoriaStampe,
    ora: datetime,
    pagine: int = PAGINE_PER_CODICE,
) -> int:
    """Cerca un codice su eBay.it e salva gli annunci. Restituisce quanti ne ha letti."""
    visti = chiamate = 0
    gia_visti: set[str] = set()
    in_fondo = True
    for numero in range(pagine):
        risposta = cliente.cerca(ricerca_per_codice(codice), offset=numero * ANNUNCI_PER_PAGINA)
        chiamate += 1
        letti: list[AnnuncioEbay] = []
        righe = risposta.get("itemSummaries") or []
        for riga in righe:
            annuncio, scarto = leggi_annuncio(riga)
            if annuncio is None:
                risultato.visti += 1
                _conta(risultato.scartati, scarto or SCARTO_SENZA_PREZZO)
            elif annuncio.id_esterno not in gia_visti:
                gia_visti.add(annuncio.id_esterno)
                letti.append(annuncio)
        visti += len(righe)
        _salva(db, letti, codice, risultato, memoria, ora)
        if len(righe) < ANNUNCI_PER_PAGINA or not risposta.get("next"):
            break  # era l'ultima pagina
    else:
        in_fondo = False  # fermata dal limite di pagine: oltre ce ne sono altri

    if in_fondo:
        risultato.rimossi += rimuovi_spariti(db, PIATTAFORMA, codice, ora)

    ricerca = db.get(RicercaEbay, codice)
    if ricerca is None:
        ricerca = RicercaEbay(codice=codice)
        db.add(ricerca)
    ricerca.ultima_ricerca = ora
    ricerca.chiamate = chiamate
    ricerca.annunci_visti = visti
    risultato.codici_cercati += 1
    risultato.ultimo_codice = codice
    return visti


# ---- Scansione: ogni carta del catalogo, le più care per prime --------------------------------


def coda_codici(db: Session, ora: datetime, giorni: int = GIORNI_PRIMA_DI_RIFARE) -> list[str]:
    """I codici da cercare, in ordine: mai cercati (dal più caro), poi i cercati da più tempo."""
    catalogo = codici_del_catalogo(db)
    ultime = {
        r.codice: r.ultima_ricerca.replace(tzinfo=r.ultima_ricerca.tzinfo or UTC)
        for r in db.scalars(select(RicercaEbay))
    }
    limite = ora - timedelta(days=giorni)
    mai = sorted((c for c in catalogo if c not in ultime), key=lambda c: (-catalogo[c], c))
    vecchi = sorted(
        (c for c in catalogo if c in ultime and ultime[c] <= limite), key=lambda c: ultime[c]
    )
    return mai + vecchi


def esegui_scansione(
    db: Session,
    cliente: ClienteEbay,
    *,
    quanti: int = CODICI_PER_GIRO,
    ora: datetime | None = None,
    codici: list[str] | None = None,
) -> RisultatoEbay:
    """Un giro: cerca i codici in coda (o quelli indicati) finché ce ne sono o finiscono le
    chiamate del giorno. Salva dopo ogni codice: se ci si ferma a metà il lavoro resta."""
    risultato = RisultatoEbay()
    inizio = ora or datetime.now(UTC)
    coda = [c.upper() for c in codici] if codici else coda_codici(db, inizio)
    memoria = MemoriaStampe()
    partite = cliente.chiamate
    for codice in coda[:quanti]:
        try:
            cerca_codice(db, cliente, codice, risultato, memoria, ora or datetime.now(UTC))
        except LimiteChiamate as errore:
            log.warning("%s", errore)
            db.rollback()  # il codice a metà si rifà al prossimo giro
            risultato.fermata_per_limite = True
            break
        db.commit()

    controlla_gruppi(db, piattaforma=PIATTAFORMA)
    db.commit()
    risultato.codici_in_coda = max(len(coda) - risultato.codici_cercati, 0)
    risultato.chiamate = cliente.chiamate - partite
    return risultato


def stato_scansione(db: Session, ora: datetime | None = None) -> dict[str, Any]:
    """Quanta parte del catalogo è stata cercata, per i messaggi."""
    ora = ora or datetime.now(UTC)
    catalogo = codici_del_catalogo(db)
    cercati = set(db.scalars(select(RicercaEbay.codice)))
    ultima = db.scalar(select(func.max(RicercaEbay.ultima_ricerca)))
    n_annunci = db.scalar(
        select(func.count())
        .select_from(Annuncio)
        .where(Annuncio.piattaforma == PIATTAFORMA, Annuncio.scartato_motivo.is_(None))
    )
    return {
        "codici_nel_catalogo": len(catalogo),
        "codici_cercati": len(cercati & catalogo.keys()),
        "codici_mai_cercati": len(catalogo.keys() - cercati),
        "codici_da_cercare_ora": len(coda_codici(db, ora)),
        "annunci_validi_salvati": n_annunci or 0,
        "ultima_ricerca": ultima.isoformat() if ultima else None,
    }


def esegui_da_ambiente(quanti: int = CODICI_PER_GIRO) -> RisultatoEbay:
    """Un giro con le chiavi del file .env. EbaySpento se mancano."""
    with ClienteEbay.da_ambiente() as cliente, nuova_sessione() as db:
        return esegui_scansione(db, cliente, quanti=quanti)
