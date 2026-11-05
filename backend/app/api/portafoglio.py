"""API del registro acquisti: cosa ha comprato l'utente, a che prezzo e in che condizione.

Ogni acquisto è una posizione del portafoglio: quante copie, il costo per copia ("quanto
l'hai pagata") e le spese accessorie totali. Tutte le API richiedono l'accesso e lavorano
solo sugli acquisti dell'utente che ha fatto la richiesta.

Il riepilogo (`/riepilogo`) dà valore, costo e profitto/perdita latente: le regole del calcolo
sono in app/portafoglio/calcolo.py. Il dettaglio di un acquisto (`/acquisti/{id}/dettaglio`)
aggiunge la carta, il valore di oggi e il ricavo netto se lo vendi. L'andamento (`/andamento`) dà
il valore delle carte che hai oggi giorno per giorno, con i prezzi di quei giorni.

Le vendite (`/vendite`) scalano le copie dell'acquisto e danno il profitto realizzato.

Un acquisto può essere una carta (raw), una carta GRADATA (società e voto, con prezzi suoi) o un
prodotto sigillato (bustina, box, case, tin, mazzo: sta in `carte` con un `tipo`, nuovo per
definizione). Raw, gradate e sigillati si valutano separatamente.
"""

from dataclasses import asdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.api.accesso import utente_corrente
from app.api.carte import get_db
from app.db.modelli import (
    TIPO_CARTA,
    Carta,
    PosizionePortafoglio,
    PrezzoFoil,
    PrezzoGiornaliero,
    PrezzoGradata,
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
    arrotonda,
    calcola_riepilogo,
    chiave_prezzo,
    condizione_foil,
    e_foil,
    e_gradata,
    esito_vendita,
    percentuale,
    totale_realizzato,
)
from app.prezzi.gradate import SOCIETA_GRADING, etichetta_grading, normalizza_voto, voto_valido
from app.prezzi.ricavo import ricavo_netto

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
    # Solo per le carte gradate: società (PSA, BGS...) e voto (9, 9.5, 10)
    societa_grading: str | None = Field(default=None, max_length=20)
    voto: Decimal | None = Field(default=None, max_digits=3, decimal_places=1)
    costo_unitario: Decimal = Field(ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2)
    spese: Decimal = Field(
        default=Decimal("0"), ge=0, le=MAX_COSTO, max_digits=12, decimal_places=2
    )
    data_acquisto: date | None = None
    ubicazione_id: int | None = None
    note: str | None = Field(default=None, max_length=1000)
    # Trovata in una bustina: non si è pagata, quindi costo e spese sono zero.
    sbustata: bool = False
    foil: bool = False

    @field_validator("societa_grading")
    @classmethod
    def _societa(cls, societa: str | None) -> str | None:
        if societa is None or not societa.strip():
            return None
        societa = societa.strip().upper()
        if societa not in SOCIETA_GRADING:
            raise ValueError(f"Società di grading non riconosciuta: {societa}.")
        return societa

    @field_validator("voto")
    @classmethod
    def _voto(cls, voto: Decimal | None) -> Decimal | None:
        if voto is None:
            return None
        if not voto_valido(voto):
            raise ValueError("Il voto va da 1 a 10, a passi di mezzo punto (9, 9.5, 10).")
        return normalizza_voto(voto)

    @model_validator(mode="after")
    def _grading_completo(self) -> "DatiAcquisto":
        if (self.societa_grading is None) != (self.voto is None):
            raise ValueError("Una carta gradata ha sia la società sia il voto.")
        if self.societa_grading is not None and self.condizione is not None:
            raise ValueError("Una carta gradata non ha condizione: conta il voto.")
        if self.societa_grading is not None and self.foil:
            raise ValueError("Per le gradate conta il voto: non c'è un prezzo foil a parte.")
        return self

    @model_validator(mode="after")
    def _sbustata_gratis(self) -> "DatiAcquisto":
        if self.sbustata:
            self.costo_unitario = Decimal("0")
            self.spese = Decimal("0")
        return self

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


def _etichetta_grading(posizione: PosizionePortafoglio) -> str | None:
    if posizione.societa_grading is None or posizione.voto is None:
        return None
    return etichetta_grading(posizione.societa_grading, posizione.voto)


class Acquisto(BaseModel):
    id: int
    carta_id: int
    codice: str
    nome: str
    tipo: str = TIPO_CARTA  # carta, oppure bustina, box, case, tin, mazzo
    quantita: int
    lingua: str
    condizione: str | None
    societa_grading: str | None = None
    voto: Decimal | None = None
    grading: str | None = None  # "PSA 9", "BGS 9.5": società e voto insieme
    costo_unitario: Decimal
    spese: Decimal
    costo_totale: Decimal
    data_acquisto: date | None
    ubicazione_id: int | None
    note: str | None
    copie_vendute: int
    sbustata: bool = False
    foil: bool = False

    @classmethod
    def da_posizione(cls, posizione: PosizionePortafoglio) -> "Acquisto":
        vendute = sum(vendita.quantita for vendita in posizione.vendite)
        return cls(
            id=posizione.id,
            carta_id=posizione.carta_id,
            codice=posizione.carta.codice,
            nome=posizione.carta.nome,
            tipo=posizione.carta.tipo,
            quantita=posizione.quantita,
            lingua=posizione.lingua,
            condizione=posizione.condizione,
            societa_grading=posizione.societa_grading,
            voto=posizione.voto,
            grading=_etichetta_grading(posizione),
            costo_unitario=posizione.costo_unitario,
            spese=posizione.spese,
            costo_totale=posizione.costo_unitario * posizione.quantita + posizione.spese,
            data_acquisto=posizione.data_acquisto,
            ubicazione_id=posizione.ubicazione_id,
            note=posizione.note,
            copie_vendute=vendute,
            sbustata=posizione.sbustata,
            foil=posizione.foil,
        )


def _con_carta():
    """Carta (con il set), ubicazione e vendite di una posizione, in una sola query."""
    return (
        joinedload(PosizionePortafoglio.carta).joinedload(Carta.set_carte),
        joinedload(PosizionePortafoglio.ubicazione),
        joinedload(PosizionePortafoglio.vendite),
    )


def _posizione_dell_utente(db: Session, utente: Utente, acquisto_id: int) -> PosizionePortafoglio:
    posizione = db.scalar(
        select(PosizionePortafoglio)
        .where(PosizionePortafoglio.id == acquisto_id, PosizionePortafoglio.utente_id == utente.id)
        .options(*_con_carta())
    )
    if posizione is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Acquisto non trovato.")
    return posizione


def controlla_lingua_della_carta(carta: Carta, lingua: str) -> None:
    """ValueError se il gioco della carta non è mai stato stampato in quella lingua."""
    gioco = carta.set_carte.gioco
    if not regole().lingua_del_gioco(gioco.codice, lingua):
        nome_lingua = next((v.nome for v in regole().lingue if v.codice == lingua), lingua)
        raise ValueError(f"{gioco.nome} non esiste in {nome_lingua.lower()}.")


def controlla_tipo_della_carta(carta: Carta, dati: DatiAcquisto) -> None:
    """ValueError se un sigillato è indicato come gradato o con una condizione, o se è indicata
    foil una carta che non ha una versione foil a parte."""
    if dati.foil and not carta.foil_a_parte:
        raise ValueError("Questa carta non ha una versione foil a parte.")
    if carta.tipo == TIPO_CARTA:
        return
    if dati.sbustata:
        raise ValueError("Da una bustina escono carte singole, non prodotti sigillati.")
    if dati.societa_grading is not None:
        raise ValueError("Solo le carte singole si possono gradare, non i prodotti sigillati.")
    if dati.condizione is not None:
        raise ValueError("Un prodotto sigillato è nuovo: non ha una condizione.")


def _controlla_riferimenti(db: Session, utente: Utente, dati: DatiAcquisto) -> None:
    carta = db.get(Carta, dati.carta_id)
    if carta is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Carta non trovata.")
    try:
        controlla_lingua_della_carta(carta, dati.lingua)
    except ValueError as errore:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(errore)) from None
    try:
        controlla_tipo_della_carta(carta, dati)
    except ValueError as errore:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(errore)) from None
    if dati.ubicazione_id is not None:
        ubicazione = db.get(Ubicazione, dati.ubicazione_id)
        if ubicazione is None or ubicazione.utente_id != utente.id:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ubicazione non trovata.")


def _applica(posizione: PosizionePortafoglio, dati: DatiAcquisto) -> None:
    posizione.carta_id = dati.carta_id
    posizione.quantita = dati.quantita
    posizione.lingua = dati.lingua
    posizione.condizione = dati.condizione
    posizione.societa_grading = dati.societa_grading
    posizione.voto = dati.voto
    posizione.costo_unitario = dati.costo_unitario
    posizione.spese = dati.spese
    posizione.data_acquisto = dati.data_acquisto
    posizione.ubicazione_id = dati.ubicazione_id
    posizione.note = dati.note
    posizione.sbustata = dati.sbustata
    posizione.foil = dati.foil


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
    # Qui e non in cima: le notifiche importano la wishlist, che importa questo file.
    from app.api.fiera import _doppioni
    from app.notifiche.amici import avvisa_doppioni, ha_amici

    prima = {d.carta_id for d in _doppioni(db, utente)} if ha_amici(db, utente.id) else None
    posizione = PosizionePortafoglio(utente_id=utente.id)
    _applica(posizione, dati)
    db.add(posizione)
    db.flush()
    if prima is not None:
        # Doppioni nuovi: carte che prima non lo erano. Gli amici che le cercano vengono avvisati.
        ora = {d.carta_id for d in _doppioni(db, utente)}
        avvisa_doppioni(db, utente, ora - prima)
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
            "Hai già registrato vendite di questo acquisto: "
            "annullale prima di toglierlo dalla collezione.",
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
    # Per disegnare la riga senza altre chiamate
    immagine_url: str | None = None
    rarita: str | None = None
    set_nome: str | None = None
    ubicazione: str | None = None
    data_acquisto: date | None = None
    creato_il: datetime | None = None  # per riconoscere l'ultima carta aggiunta
    tipo: str = TIPO_CARTA  # carta, oppure bustina, box, case, tin, mazzo
    grading: str | None = None  # "PSA 9": carta gradata, valutata con i prezzi delle gradate
    sbustata: bool = False  # trovata in una bustina, non comprata
    foil: bool = False  # la versione foil di una carta che esiste anche normale


def _dati_carta(posizione: PosizionePortafoglio) -> dict:
    return {
        "tipo": posizione.carta.tipo,
        "grading": _etichetta_grading(posizione),
        "immagine_url": posizione.carta.immagine_url,
        "rarita": posizione.carta.rarita,
        "set_nome": posizione.carta.set_carte.nome,
        "ubicazione": posizione.ubicazione.nome if posizione.ubicazione else None,
        "data_acquisto": posizione.data_acquisto,
        "creato_il": posizione.creato_il,
        "sbustata": posizione.sbustata,
        "foil": posizione.foil,
    }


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
    calcolato su più offerte (ci possono essere due righe Near Mint: Mint e Near Mint).

    Le chiavi delle carte gradate ((carta, lingua, "PSA 9")) si cercano tra i prezzi delle
    gradate, mai tra quelli delle raw: il prezzo di una PSA 9 non è quello della stessa carta
    non gradata. Lo stesso per le foil ((carta, lingua, "NM foil")), tra i prezzi delle foil."""
    ultimo = db.scalar(select(func.max(PrezzoGiornaliero.data)))
    if not chiavi or ultimo is None:
        return {}
    da_cercare = {c for c in chiavi if not e_gradata(c) and not e_foil(c)}
    righe = (
        db.scalars(
            select(PrezzoGiornaliero).where(
                PrezzoGiornaliero.carta_id.in_({c for c, _, _ in da_cercare}),
                PrezzoGiornaliero.lingua.in_({lingua for _, lingua, _ in da_cercare}),
                PrezzoGiornaliero.condizione.in_({cond for _, _, cond in da_cercare}),
                PrezzoGiornaliero.data >= ultimo - timedelta(days=GIORNI_FINESTRA_PREZZI),
                PrezzoGiornaliero.fonte == "cardtrader",
            )
        )
        if da_cercare
        else []
    )
    migliori: dict[ChiavePrezzo, PrezzoRiferimento] = {}
    for riga in righe:
        chiave = (riga.carta_id, riga.lingua, riga.condizione)
        if chiave not in chiavi:
            continue
        attuale = migliori.get(chiave)
        if attuale is None or (riga.data, riga.n_offerte) > (attuale.data, attuale.n_offerte):
            migliori[chiave] = PrezzoRiferimento(
                valore=riga.valore, n_offerte=riga.n_offerte, data=riga.data
            )
    migliori.update(_prezzi_gradate(db, {c for c in chiavi if e_gradata(c)}, ultimo))
    migliori.update(_prezzi_foil(db, {c for c in chiavi if e_foil(c)}, ultimo))
    return migliori


def _prezzi_foil(
    db: Session, chiavi: set[ChiavePrezzo], ultimo: date
) -> dict[ChiavePrezzo, PrezzoRiferimento]:
    """Come _prezzi_di_riferimento, per le versioni foil."""
    if not chiavi:
        return {}
    righe = db.scalars(
        select(PrezzoFoil).where(
            PrezzoFoil.carta_id.in_({c for c, _, _ in chiavi}),
            PrezzoFoil.data >= ultimo - timedelta(days=GIORNI_FINESTRA_PREZZI),
            PrezzoFoil.fonte == "cardtrader",
        )
    )
    migliori: dict[ChiavePrezzo, PrezzoRiferimento] = {}
    for riga in righe:
        chiave = (riga.carta_id, riga.lingua, condizione_foil(riga.condizione or ""))
        if chiave not in chiavi:
            continue
        attuale = migliori.get(chiave)
        if attuale is None or (riga.data, riga.n_offerte) > (attuale.data, attuale.n_offerte):
            migliori[chiave] = PrezzoRiferimento(
                valore=riga.valore, n_offerte=riga.n_offerte, data=riga.data
            )
    return migliori


def _prezzi_gradate(
    db: Session, chiavi: set[ChiavePrezzo], ultimo: date
) -> dict[ChiavePrezzo, PrezzoRiferimento]:
    """Come _prezzi_di_riferimento, per le carte gradate."""
    if not chiavi:
        return {}
    righe = db.scalars(
        select(PrezzoGradata).where(
            PrezzoGradata.carta_id.in_({c for c, _, _ in chiavi}),
            PrezzoGradata.lingua.in_({lingua for _, lingua, _ in chiavi}),
            PrezzoGradata.societa.in_({g.split(" ")[0] for _, _, g in chiavi}),
            PrezzoGradata.data >= ultimo - timedelta(days=GIORNI_FINESTRA_PREZZI),
            PrezzoGradata.fonte == "cardtrader",
        )
    )
    migliori: dict[ChiavePrezzo, PrezzoRiferimento] = {}
    for riga in righe:
        chiave = (riga.carta_id, riga.lingua, etichetta_grading(riga.societa, riga.voto))
        if chiave not in chiavi:
            continue
        attuale = migliori.get(chiave)
        if attuale is None or (riga.data, riga.n_offerte) > (attuale.data, attuale.n_offerte):
            migliori[chiave] = PrezzoRiferimento(
                valore=riga.valore, n_offerte=riga.n_offerte, data=riga.data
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
    posizioni = _posizioni_dell_utente(db, utente)
    aperte = [_aperta(p) for p in posizioni]
    prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(p) for p in aperte if p.copie > 0})
    dati = asdict(calcola_riepilogo(aperte, prezzi, commissione))
    per_id = {p.id: p for p in posizioni}
    dati["righe"] = [riga | _dati_carta(per_id[riga["posizione_id"]]) for riga in dati["righe"]]
    return RiepilogoPortafoglio(**dati)


def _posizioni_dell_utente(db: Session, utente: Utente) -> list[PosizionePortafoglio]:
    return list(
        db.scalars(
            select(PosizionePortafoglio)
            .where(PosizionePortafoglio.utente_id == utente.id)
            .options(*_con_carta())
        ).unique()
    )


def _aperta(p: PosizionePortafoglio) -> PosizioneAperta:
    return PosizioneAperta(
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
        grading=_etichetta_grading(p),
        sigillato=p.carta.tipo != TIPO_CARTA,
        foil=p.foil,
    )


# ---- Dettaglio di un acquisto ----

# "Netto se vendi su Vinted": chi vende su Vinted non paga commissioni e la spedizione la paga
# chi compra (vedi app/prezzi/ricavo.py), quindi oggi il netto coincide con il valore.
CANALE_DETTAGLIO = "vinted_it"


class DettaglioAcquisto(Acquisto):
    rarita: str | None
    versione: str | None
    immagine_url: str | None
    set_nome: str
    ubicazione: str | None
    copie: int  # rimaste, tolte quelle vendute
    valutazione: RigaRiepilogo | None  # None se le copie sono state vendute tutte
    canale_netto: str
    netto: Decimal | None  # quanto incassi vendendo le copie rimaste su quel canale
    tariffe_verificate: bool


@router.get("/acquisti/{acquisto_id}/dettaglio", response_model=DettaglioAcquisto)
def dettaglio_acquisto(
    acquisto_id: int,
    utente: Annotated[Utente, Depends(utente_corrente)],
    db: Session = Depends(get_db),
):
    """Un acquisto con la carta, il valore di oggi e il ricavo netto se lo vendi."""
    posizione = _posizione_dell_utente(db, utente, acquisto_id)
    aperta = _aperta(posizione)
    prezzi = _prezzi_di_riferimento(db, {chiave_prezzo(aperta)} if aperta.copie else set())
    righe = asdict(calcola_riepilogo([aperta], prezzi))["righe"]
    valutazione = RigaRiepilogo(**(righe[0] | _dati_carta(posizione))) if righe else None
    ricavo = (
        ricavo_netto(valutazione.valore, canale=CANALE_DETTAGLIO)
        if valutazione and valutazione.valore is not None
        else None
    )
    carta = posizione.carta
    return DettaglioAcquisto(
        **Acquisto.da_posizione(posizione).model_dump(),
        rarita=carta.rarita,
        versione=carta.versione,
        immagine_url=carta.immagine_url,
        set_nome=carta.set_carte.nome,
        ubicazione=posizione.ubicazione.nome if posizione.ubicazione else None,
        copie=aperta.copie,
        valutazione=valutazione,
        canale_netto=CANALE_DETTAGLIO,
        netto=ricavo.netto if ricavo else None,
        tariffe_verificate=ricavo.tariffe_verificate if ricavo else False,
    )


# ---- Andamento del valore ----

GIORNI_ANDAMENTO_MASSIMI = 400


class PuntoAndamento(BaseModel):
    data: date
    valore: Decimal  # copie di oggi x prezzi di quel giorno, solo le carte con un prezzo
    n_valutate: int  # quante posizioni avevano un prezzo quel giorno


class AndamentoPortafoglio(BaseModel):
    valuta: str = "EUR"
    giorni: int
    punti: list[PuntoAndamento]  # un punto per ogni giorno con un aggiornamento dei prezzi
    # Primo punto contro l'ultimo, contando solo le posizioni che hanno un prezzo in entrambi:
    # così una carta senza prezzo all'inizio non sembra un guadagno.
    variazione: Decimal | None
    variazione_percentuale: Decimal | None


@router.get("/andamento", response_model=AndamentoPortafoglio)
def andamento_portafoglio(
    utente: Annotated[Utente, Depends(utente_corrente)],
    giorni: Annotated[int, Query(ge=1, le=GIORNI_ANDAMENTO_MASSIMI)] = 30,
    db: Session = Depends(get_db),
):
    """Quanto valevano, giorno per giorno, le carte che hai oggi. Non tiene conto di quando le
    hai comprate: dice come si è mosso il mercato delle tue carte."""
    aperte = [p for p in map(_aperta, _posizioni_dell_utente(db, utente)) if p.copie > 0]
    ultimo = db.scalar(select(func.max(PrezzoGiornaliero.data)))
    vuoto = AndamentoPortafoglio(
        giorni=giorni, punti=[], variazione=None, variazione_percentuale=None
    )
    if not aperte or ultimo is None:
        return vuoto

    inizio = ultimo - timedelta(days=giorni)
    chiavi = {chiave_prezzo(p) for p in aperte}
    righe = db.scalars(
        select(PrezzoGiornaliero).where(
            PrezzoGiornaliero.carta_id.in_({c for c, _, _ in chiavi}),
            PrezzoGiornaliero.data >= inizio - timedelta(days=GIORNI_FINESTRA_PREZZI),
            PrezzoGiornaliero.data <= ultimo,
            PrezzoGiornaliero.fonte == "cardtrader",
        )
    )
    # Per ogni chiave i prezzi giorno per giorno; a parità di giorno quello con più offerte
    storico: dict[ChiavePrezzo, dict[date, tuple[int, Decimal]]] = {}
    for riga in righe:
        chiave = (riga.carta_id, riga.lingua, riga.condizione)
        if chiave not in chiavi:
            continue
        giorni_chiave = storico.setdefault(chiave, {})
        if riga.data not in giorni_chiave or riga.n_offerte > giorni_chiave[riga.data][0]:
            giorni_chiave[riga.data] = (riga.n_offerte, riga.valore)
    righe_foil = db.scalars(
        select(PrezzoFoil).where(
            PrezzoFoil.carta_id.in_({c for c, _, _ in chiavi}),
            PrezzoFoil.data >= inizio - timedelta(days=GIORNI_FINESTRA_PREZZI),
            PrezzoFoil.data <= ultimo,
            PrezzoFoil.fonte == "cardtrader",
        )
    )
    for riga in righe_foil:
        chiave = (riga.carta_id, riga.lingua, condizione_foil(riga.condizione or ""))
        if chiave not in chiavi:
            continue
        giorni_chiave = storico.setdefault(chiave, {})
        if riga.data not in giorni_chiave or riga.n_offerte > giorni_chiave[riga.data][0]:
            giorni_chiave[riga.data] = (riga.n_offerte, riga.valore)

    date_punti = sorted({d for g in storico.values() for d in g if inizio <= d <= ultimo})
    if not date_punti:
        return vuoto

    def prezzo_al(chiave: ChiavePrezzo, quando: date) -> Decimal | None:
        """L'ultimo prezzo noto fino a quel giorno, se non è più vecchio della finestra."""
        validi = [
            d
            for d in storico.get(chiave, {})
            if quando - timedelta(days=GIORNI_FINESTRA_PREZZI) <= d <= quando
        ]
        return storico[chiave][max(validi)][1] if validi else None

    punti = []
    for quando in date_punti:
        valutate = [
            (p, prezzo)
            for p in aperte
            if (prezzo := prezzo_al(chiave_prezzo(p), quando)) is not None
        ]
        punti.append(
            PuntoAndamento(
                data=quando,
                valore=arrotonda(sum((prezzo * p.copie for p, prezzo in valutate), Decimal(0))),
                n_valutate=len(valutate),
            )
        )

    variazione = variazione_percentuale = None
    if len(date_punti) > 1:
        prima = dopo = Decimal(0)
        for p in aperte:
            a = prezzo_al(chiave_prezzo(p), date_punti[0])
            b = prezzo_al(chiave_prezzo(p), date_punti[-1])
            if a is not None and b is not None:
                prima += a * p.copie
                dopo += b * p.copie
        if prima > 0:
            variazione = arrotonda(dopo - prima)
            variazione_percentuale = percentuale(dopo - prima, prima)
    return AndamentoPortafoglio(
        giorni=giorni,
        punti=punti,
        variazione=variazione,
        variazione_percentuale=variazione_percentuale,
    )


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
    tipo: str = TIPO_CARTA  # carta, oppure bustina, box, case, tin, mazzo
    grading: str | None = None  # "PSA 9" se era una carta gradata
    immagine_url: str | None = None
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
        tipo=posizione.carta.tipo,
        grading=_etichetta_grading(posizione),
        immagine_url=posizione.carta.immagine_url,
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
    acquisto_id: Annotated[
        int | None, Query(description="solo le vendite di questo acquisto")
    ] = None,
    db: Session = Depends(get_db),
):
    """Vendite dell'utente, con il profitto realizzato di ognuna e in totale."""
    filtro = [PosizionePortafoglio.utente_id == utente.id]
    if acquisto_id is not None:
        filtro.append(PosizionePortafoglio.id == acquisto_id)
    vendite = db.scalars(
        select(Vendita)
        .join(Vendita.posizione)
        .where(*filtro)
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
