"""API del registro acquisti: cosa ha comprato l'utente, a che prezzo e in che condizione.

Ogni acquisto è una posizione del portafoglio: quante copie, il costo per copia ("quanto
l'hai pagata") e le spese accessorie totali. Tutte le API richiedono l'accesso e lavorano
solo sugli acquisti dell'utente che ha fatto la richiesta.

Il riepilogo (`/riepilogo`) dà valore, costo e profitto/perdita latente: le regole del calcolo
sono in app/portafoglio/calcolo.py.

Le vendite (`/vendite`) scalano le copie dell'acquisto e danno il profitto realizzato.

Mancano ancora i prodotti sigillati (card "Prodotti sigillati e carte gradate").
"""

from dataclasses import asdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.db.modelli import (
    Carta,
    PosizionePortafoglio,
    PrezzoGiornaliero,
    Ubicazione,
    Utente,
    Vendita,
)
from app.domain.regole import regole
from app.portafoglio.calcolo import (
    COMMISSIONE_PREDEFINITA,
    ChiavePrezzo,
    EsitoVendita,
    PosizioneAperta,
    PrezzoRiferimento,
    TotaleRealizzato,
    VenditaFatta,
    calcola_riepilogo,
    chiave_prezzo,
    esito_vendita,
    totale_realizzato,
)

router = APIRouter(prefix="/api/portafoglio", tags=["portafoglio"])

MAX_QUANTITA = 10_000
MAX_COSTO = Decimal("1000000")


def _codici_attivi(voci) -> set[str]:
    return {voce.codice for voce in voci if voce.attiva}


class DatiAcquisto(BaseModel):
    carta_id: int
    quantita: int = Field(ge=1, le=MAX_QUANTITA)
    lingua: str = Field(max_length=10)
    condizione: str | None = Field(default=None, max_length=10)
    costo_unitario: Decimal = Field(ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2)
    spese: Decimal = Field(
        default=Decimal("0"), ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2
    )
    data_acquisto: date | None = None
    ubicazione_id: int | None = None
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("lingua")
    @classmethod
    def _lingua(cls, lingua: str) -> str:
        if lingua not in _codici_attivi(regole().lingue):
            raise ValueError(f"Lingua non riconosciuta: {lingua}.")
        return lingua

    @field_validator("condizione")
    @classmethod
    def _condizione(cls, condizione: str | None) -> str | None:
        if condizione is None:
            return None
        if condizione not in _codici_attivi(regole().condizioni):
            raise ValueError(f"Condizione non riconosciuta: {condizione}.")
        return condizione

    @field_validator("note")
    @classmethod
    def _note(cls, note: str | None) -> str | None:
        return (note or "").strip() or None


class Acquisto(BaseModel):
    id: int
    carta_id: int
    codice: str
    nome: str
    quantita: int
    lingua: str
    condizione: str | None
    costo_unitario: Decimal
    spese: Decimal
    costo_totale: Decimal
    data_acquisto: date | None
    ubicazione_id: int | None
    note: str | None
    copie_vendute: int

    @classmethod
    def da_posizione(cls, posizione: PosizionePortafoglio) -> "Acquisto":
        vendute = sum(vendita.quantita for vendita in posizione.vendite)
        return cls(
            id=posizione.id,
            carta_id=posizione.carta_id,
            codice=posizione.carta.codice,
            nome=posizione.carta.nome,
            quantita=posizione.quantita,
            lingua=posizione.lingua,
            condizione=posizione.condizione,
            costo_unitario=posizione.costo_unitario,
            spese=posizione.spese,
            costo_totale=posizione.costo_unitario * posizione.quantita + posizione.spese,
            data_acquisto=posizione.data_acquisto,
            ubicazione_id=posizione.ubicazione_id,
            note=posizione.note,
            copie_vendute=vendute,
        )


def _posizione_dell_utente(db: Session, utente: Utente, acquisto_id: int) -> PosizionePortafoglio:
    posizione = db.scalar(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.id == acquisto_id, PosizionePortafoglio.utente_id == utente.id)
        .options(joinedload(PosizionePortafoglio.carta), joinedload(PosizionePortafoglio.vendite))
    )
    if posizione is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Acquisto non trovato.")
    return posizione


def _controlla_riferimenti(db: Session, utente: Utente, dati: DatiAcquisto) -> None:
    if db.get(Carta, dati.carta_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carta non trovata.")
    if dati.ubicazione_id is not None:
        ubicazione = db.get(Ubicazione, dati.ubicazione_id)
        if ubicazione is None or ubicazione.utente_id != utente.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ubicazione non trovata.")


def _applica(posizione: PosizionePortafoglio, dati: DatiAcquisto) -> None:
    posizione.carta_id = dati.carta_id
    posizione.quantita = dati.quantita
    posizione.lingua = dati.lingua
    posizione.condizione = dati.condizione
    posizione.costo_unitario = dati.costo_unitario
    posizione.spese = dati.spese
    posizione.data_acquisto = dati.data_acquisto
    posizione.ubicazione_id = dati.ubicazione_id
    posizione.note = dati.note


def _ricarica(db: Session, posizione: PosizionePortafoglio) -> Acquisto:
    db.commit()
    db.refresh(posizione)
    db.refresh(posizione, attribute_names=["carta", "vendite"])
    return Acquisto.da_posizione(posizione)


@router.get("/acquisti", response_model=list[Acquisto])
def elenco_acquisti(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizioni = db.scalars(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.utente_id == utente.id)
        .options(joinedload(PosizionePortafoglio.carta), joinedload(PosizionePortafoglio.vendite))
        .order_by(
            PosizionePortafoglio.data_acquisto.desc().nulls_last(),
            PosizionePortafoglio.id.desc(),
        )
    ).unique()
    return [Acquisto.da_posizione(posizione) for posizione in posizioni]


@router.post("/acquisti", response_model=Acquisto, status_code=status.HTTP_201_CREATED)
def aggiungi_acquisto(
    dati: DatiAcquisto,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    _controlla_riferimenti(db, utente, dati)
    posizione = PosizionePortafoglio(utente_id=utente.id)
    _applica(posizione, dati)
    db.add(posizione)
    return _ricarica(db, posizione)


@router.put("/acquisti/{acquisto_id}", response_model=Acquisto)
def modifica_acquisto(
    acquisto_id: int,
    dati: DatiAcquisto,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizione = _posizione_dell_utente(db, utente, acquisto_id)
    _controlla_riferimenti(db, utente, dati)
    vendute = sum(vendita.quantita for vendita in posizione.vendite)
    if dati.quantita < vendute:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Hai già venduto {vendute} copie di questo acquisto: la quantità non può essere "
            "inferiore.",
        )
    _applica(posizione, dati)
    return _ricarica(db, posizione)


@router.delete("/acquisti/{acquisto_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_acquisto(
    acquisto_id: int,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizione = _posizione_dell_utente(db, utente, acquisto_id)
    if posizione.vendite:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Questo acquisto ha vendite collegate: non si può eliminare.",
        )
    db.delete(posizione)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Riepilogo: valore, costo e profitto/perdita latente ----

# Quanti giorni prima dell'ultimo aggiornamento si cerca ancora un prezzo per una carta
GIORNI_FINESTRA_PREZZI = 30
COMMISSIONE_MASSIMA = Decimal("0.5")


class RigaRiepilogo(BaseModel):
    posizione_id: int
    carta_id: int
    codice: str
    nome: str
    copie: int  # copie rimaste, tolte quelle vendute
    lingua: str
    condizione: str | None  # quella indicata nell'acquisto
    condizione_usata: str  # quella con cui si è cercato il prezzo (NM se non indicata)
    costo: Decimal  # costo delle copie rimaste, con la quota di spese
    prezzo_unitario: Decimal | None  # mediana CardTrader per carta, lingua e condizione
    n_offerte: int | None
    data_prezzo: date | None
    affidabilita: str | None  # alta, media, bassa, in base a quante offerte
    valore: Decimal | None
    profitto: Decimal | None
    profitto_percentuale: Decimal | None
    avvisi: list[str]  # senza_prezzo, condizione_ipotizzata, poche_offerte, prezzo_datato


class RiepilogoPortafoglio(BaseModel):
    valuta: str = "EUR"
    fonte_prezzi: str = "cardtrader"
    commissione: Decimal  # percentuale di commissione di vendita usata per il netto (0.10 = 10%)
    data_prezzo_piu_recente: date | None
    n_posizioni: int
    n_copie: int
    n_senza_prezzo: int
    costo_totale: Decimal  # tutte le copie rimaste
    costo_valutato: Decimal  # solo le posizioni che hanno un prezzo
    costo_senza_prezzo: Decimal
    valore_totale: Decimal
    profitto_latente: Decimal  # valore_totale - costo_valutato
    profitto_latente_percentuale: Decimal | None
    valore_netto: Decimal  # dopo la commissione di vendita; la spedizione non è compresa
    profitto_latente_netto: Decimal
    profitto_latente_netto_percentuale: Decimal | None
    righe: list[RigaRiepilogo]


def _prezzi_di_riferimento(
    db: Session, chiavi: set[ChiavePrezzo]
) -> dict[ChiavePrezzo, PrezzoRiferimento]:
    """Per ogni (carta, lingua, condizione) il prezzo più recente, e a parità di giorno quello
    calcolato su più offerte (ci possono essere due righe Near Mint: Mint e Near Mint)."""
    ultimo = db.scalar(select(func.max(PrezzoGiornaliero.data)))
    if not chiavi or ultimo is None:
        return {}
    righe = db.scalars(
        select(PrezzoGiornaliero).where(
            PrezzoGiornaliero.carta_id.in_({c for c, _, _ in chiavi}),
            PrezzoGiornaliero.lingua.in_({lingua for _, lingua, _ in chiavi}),
            PrezzoGiornaliero.condizione.in_({condizione for _, _, condizione in chiavi}),
            PrezzoGiornaliero.data >= ultimo - timedelta(days=GIORNI_FINESTRA_PREZZI),
            PrezzoGiornaliero.fonte == "cardtrader",
        )
    )
    migliori: dict[ChiavePrezzo, PrezzoRiferimento] = {}
    for riga in righe:
        chiave = (riga.carta_id, riga.lingua, riga.condizione)
        if chiave not in chiavi:
            continue
        attuale = migliori.get(chiave)
        if attuale is None or (riga.data, riga.n_offerte) > (attuale.data, attuale.n_offerte):
            migliori[chiave] = PrezzoRiferimento(
                mediana=riga.prezzo_mediana, n_offerte=riga.n_offerte, data=riga.data
            )
    return migliori


@router.get("/riepilogo", response_model=RiepilogoPortafoglio)
def riepilogo_portafoglio(
    utente: Annotated[Utente, Depends(utente_corrente)],
    commissione: Annotated[
        Decimal,
        Query(
            ge=0,
            le=COMMISSIONE_MASSIMA,
            description="commissione di vendita per il valore netto, es. 0.10 = 10%",
        ),
    ] = COMMISSIONE_PREDEFINITA,
    db: Session = Depends(get_db),
):
    """Valore, costo e profitto/perdita latente del portafoglio dell'utente."""
    posizioni = db.scalars(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.utente_id == utente.id)
        .options(joinedload(PosizionePortafoglio.carta), joinedload(PosizionePortafoglio.vendite))
    ).unique()
    aperte = [
        PosizioneAperta(
            id=p.id,
            carta_id=p.carta_id,
            codice=p.carta.codice,
            nome=p.carta.nome,
            quantita=p.quantita,
            vendute=sum(vendita.quantita for vendita in p.vendite),
            lingua=p.lingua,
            condizione=p.condizione,
            costo_unitario=p.costo_unitario,
            spese=p.spese,
        )
        for p in posizioni
    ]
    prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(p) for p in aperte if p.copie > 0})
    return RiepilogoPortafoglio(**asdict(calcola_riepilogo(aperte, prezzi, commissione)))


# ---- Vendite e profitto realizzato ----


class DatiVendita(BaseModel):
    quantita: int = Field(ge=1, le=MAX_QUANTITA)
    prezzo_unitario: Decimal = Field(ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2)
    # commissioni e spedizione a carico di chi vende, in totale
    spese: Decimal = Field(
        default=Decimal("0"), ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2
    )
    data_vendita: date
    piattaforma: str | None = Field(default=None, max_length=30)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("piattaforma", "note")
    @classmethod
    def _testo(cls, testo: str | None) -> str | None:
        return (testo or "").strip() or None


class VenditaRegistrata(BaseModel):
    id: int
    acquisto_id: int
    carta_id: int
    codice: str
    nome: str
    lingua: str
    condizione: str | None
    quantita: int
    prezzo_unitario: Decimal
    spese: Decimal
    data_vendita: date
    piattaforma: str | None
    note: str | None
    ricavo: Decimal  # prezzo x copie, prima delle spese
    costo: Decimal  # costo delle copie vendute, con la quota di spese d'acquisto
    profitto: Decimal  # ricavo - spese - costo
    profitto_percentuale: Decimal | None


class RiepilogoVendite(BaseModel):
    valuta: str = "EUR"
    n_vendite: int
    n_copie: int
    ricavo: Decimal
    spese: Decimal
    costo: Decimal
    profitto_realizzato: Decimal
    profitto_realizzato_percentuale: Decimal | None
    vendite: list[VenditaRegistrata]  # dalla più recente


def _vendita_registrata(vendita: Vendita, esito: EsitoVendita) -> VenditaRegistrata:
    posizione = vendita.posizione
    return VenditaRegistrata(
        id=vendita.id,
        acquisto_id=posizione.id,
        carta_id=posizione.carta_id,
        codice=posizione.carta.codice,
        nome=posizione.carta.nome,
        lingua=posizione.lingua,
        condizione=posizione.condizione,
        quantita=vendita.quantita,
        prezzo_unitario=vendita.prezzo_unitario,
        spese=vendita.spese,
        data_vendita=vendita.data_vendita,
        piattaforma=vendita.piattaforma,
        note=vendita.note,
        ricavo=esito.ricavo,
        costo=esito.costo,
        profitto=esito.profitto,
        profitto_percentuale=esito.profitto_percentuale,
    )


def _esito(vendita: Vendita) -> EsitoVendita:
    posizione = vendita.posizione
    return esito_vendita(
        VenditaFatta(
            id=vendita.id,
            quantita=vendita.quantita,
            prezzo_unitario=vendita.prezzo_unitario,
            spese=vendita.spese,
            quantita_acquistata=posizione.quantita,
            costo_unitario=posizione.costo_unitario,
            spese_acquisto=posizione.spese,
        )
    )


@router.post(
    "/acquisti/{acquisto_id}/vendite",
    response_model=VenditaRegistrata,
    status_code=status.HTTP_201_CREATED,
)
def registra_vendita(
    acquisto_id: int,
    dati: DatiVendita,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    posizione = _posizione_dell_utente(db, utente, acquisto_id)
    vendute = sum(vendita.quantita for vendita in posizione.vendite)
    rimaste = posizione.quantita - vendute
    if dati.quantita > rimaste:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Di questo acquisto restano {rimaste} copie: non puoi venderne {dati.quantita}.",
        )
    vendita = Vendita(posizione=posizione, **dati.model_dump())
    db.add(vendita)
    db.commit()
    db.refresh(vendita)
    return _vendita_registrata(vendita, _esito(vendita))


@router.get("/vendite", response_model=RiepilogoVendite)
def elenco_vendite(
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Vendite dell'utente, con il profitto realizzato di ognuna e in totale."""
    vendite = db.scalars(
        select(Vendita)
        .join(Vendita.posizione)
        .where(PosizionePortafoglio.utente_id == utente.id)
        .options(joinedload(Vendita.posizione).joinedload(PosizionePortafoglio.carta))
        .order_by(Vendita.data_vendita.desc(), Vendita.id.desc())
    ).unique()
    coppie = [(vendita, _esito(vendita)) for vendita in vendite]
    totale: TotaleRealizzato = totale_realizzato(
        [(vendita.quantita, esito) for vendita, esito in coppie]
    )
    return RiepilogoVendite(
        n_vendite=totale.n_vendite,
        n_copie=totale.n_copie,
        ricavo=totale.ricavo,
        spese=totale.spese,
        costo=totale.costo,
        profitto_realizzato=totale.profitto,
        profitto_realizzato_percentuale=totale.profitto_percentuale,
        vendite=[_vendita_registrata(vendita, esito) for vendita, esito in coppie],
    )


@router.delete("/vendite/{vendita_id}", status_code=status.HTTP_204_NO_CONTENT)
def elimina_vendita(
    vendita_id: int,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Annulla una vendita registrata per errore: le copie tornano in portafoglio."""
    vendita = db.scalar(
        select(Vendita)
        .join(Vendita.posizione)
        .where(Vendita.id == vendita_id, PosizionePortafoglio.utente_id == utente.id)
    )
    if vendita is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vendita non trovata.")
    db.delete(vendita)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
