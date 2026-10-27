"""Forma delle risposte delle API. I prezzi sono in euro, come numeri."""

from datetime import date

from pydantic import BaseModel


class SetRiassunto(BaseModel):
    codice: str
    nome: str


class SetConConteggio(SetRiassunto):
    gioco: str
    n_carte: int


class CartaInLista(BaseModel):
    id: int
    codice: str
    nome: str
    rarita: str | None
    versione: str | None
    immagine_url: str | None
    set: SetRiassunto
    # Mediana delle offerte Near Mint dell'ultimo aggiornamento, per lingua (es. {"en": 1.08})
    prezzi_nm: dict[str, float]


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
    mediana: float
    massimo: float


class PuntoStorico(BaseModel):
    data: date
    lingua: str
    mediana: float
    n_offerte: int


class CartaDettaglio(BaseModel):
    id: int
    codice: str
    nome: str
    rarita: str | None
    versione: str | None
    immagine_url: str | None
    set: SetRiassunto
    gioco: str
    cardmarket_ids: list[int]
    tcgplayer_id: str | None
    cardtrader_id: int | None
    prezzi: list[PrezzoRiga]  # ultimo aggiornamento, tutte le lingue e condizioni
    storico_nm: list[PuntoStorico]  # un punto al giorno per lingua, solo Near Mint
