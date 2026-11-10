"""Forma delle risposte delle API. I prezzi sono in euro, come numeri."""

from datetime import date, datetime

from pydantic import BaseModel


class SetRiassunto(BaseModel):
    codice: str
    nome: str


class SetConConteggio(SetRiassunto):
    gioco: str
    n_carte: int


class GiocoConConteggio(BaseModel):
    codice: str
    nome: str
    n_carte: int


class CartaInLista(BaseModel):
    id: int
    codice: str
    nome: str
    rarita: str | None
    versione: str | None
    immagine_url: str | None
    set: SetRiassunto
    tipo: str = "carta"  # carta, oppure un sigillato: bustina, box, case, tin, mazzo
    # Mediana delle offerte Near Mint dell'ultimo aggiornamento, per lingua (es. {"en": 1.08})
    prezzi_nm: dict[str, float]
    vinted: "RiassuntoVinted | None" = None


class ListaCarte(BaseModel):
    totale: int
    limite: int
    offset: int
    ultimo_aggiornamento: date | None
    carte: list[CartaInLista]


class PrezzoRiga(BaseModel):
    data: date
    lingua: str
    condizione: str | None  # la nostra (NM, EX...), vuota se non ha corrispondenza
    condizione_originale: str  # come la scrive la fonte
    fonte: str
    n_offerte: int
    minimo: float
    mediana: float  # mediana delle offerte: estremo alto della fascia
    massimo: float
    # quanto vale: mediana delle 3 offerte più basse (la mediana nei giorni prima del 28/10/2026)
    valore: float


class PuntoStorico(BaseModel):
    data: date
    lingua: str
    valore: float  # vedi PrezzoRiga.valore
    n_offerte: int


class PrezzoGradataRiga(BaseModel):
    """Prezzo di una carta gradata (ultimo aggiornamento): separato da quello delle raw."""

    data: date
    lingua: str
    societa: str  # PSA, BGS...
    voto: float
    grading: str  # "PSA 9": società e voto insieme
    n_offerte: int
    minimo: float
    mediana: float
    massimo: float
    valore: float  # prezzo di mercato: mediana delle 3 offerte più basse


class CartaDettaglio(BaseModel):
    id: int
    codice: str
    nome: str
    rarita: str | None
    versione: str | None
    immagine_url: str | None
    set: SetRiassunto
    tipo: str = "carta"  # carta, oppure un sigillato: bustina, box, case, tin, mazzo
    gioco: str
    gioco_codice: str
    cardmarket_ids: list[int]
    tcgplayer_id: str | None
    cardtrader_id: int | None
    prezzi: list[PrezzoRiga]  # ultimo aggiornamento, tutte le lingue e condizioni
    storico_nm: list[PuntoStorico]  # un punto al giorno per lingua, solo Near Mint
    gradate: list[PrezzoGradataRiga] = []  # prezzi per società e voto, vuoto per sigillati
    foil_a_parte: bool = False  # esiste sia normale sia foil, con prezzi diversi (Lorcana)
    foil: list[PrezzoRiga] = []  # prezzi della versione foil, ultimo aggiornamento
    vinted: "DettaglioVinted | None" = None
    ebay: "DettaglioVinted | None" = (
        None  # annunci attivi di eBay.it (prezzi richiesti, non venduti)
    )


class RiassuntoVinted(BaseModel):
    """Annunci Vinted abbinati a questa stampa (non a tutte le versioni con lo stesso codice)."""

    n_annunci: int
    minimo: float
    mediana: float
    massimo: float


class VintedPerLingua(BaseModel):
    lingua: str | None  # None = il titolo non dice la lingua
    n_annunci: int
    minimo: float
    mediana: float


class AnnuncioVinted(BaseModel):
    titolo: str
    prezzo: float
    condizione: str | None  # come la scrive Vinted
    lingua: str | None
    indizi: list[str]  # parole del titolo che fanno pensare a una versione (alt art, wanted...)
    # come è stata scelta la stampa: unica, indizi, presunta; ambiguo o prezzo_anomalo se incerto
    abbinamento: str | None
    # il titolo ha il nome della carta ("giusto"), ne nomina un'altra ("altro"), o nessuno (None)
    nome_nel_titolo: str | None = None
    spedizione: float | None = None  # eBay la dice, Vinted no
    data: datetime | None = None  # quando è stato messo in vendita (eBay)
    url: str


class DettaglioVinted(BaseModel):
    codice: str
    riassunto: RiassuntoVinted | None
    per_lingua: list[VintedPerLingua]
    annunci: list[AnnuncioVinted]  # abbinati a questa stampa, i più economici
    n_annunci_mostrati: int
    # stesso codice ma stampa non determinata: fuori dai prezzi, mostrati a parte
    incerti: list[AnnuncioVinted]
    n_incerti: int
    n_altre_stampe: int  # annunci con lo stesso codice abbinati a un'altra stampa
    scartati: dict[str, int]  # annunci con lo stesso codice esclusi (gradate, lotti...)
    ultima_passata: datetime | None


# CartaInLista e CartaDettaglio citano modelli definiti più in basso
CartaInLista.model_rebuild()
CartaDettaglio.model_rebuild()
