"""Ricavo netto: quanto resta in tasca vendendo a un certo prezzo.

Il prezzo della stima è quello che paga chi compra. Da lì si tolgono la commissione del canale
di vendita e il costo della spedizione: il resto è il ricavo netto potenziale.

    netto = lordo - lordo * commissione% - commissione fissa - spedizione

**Le tariffe qui sotto sono stime da verificare** (vedi `tariffe_verificate`): le commissioni vere
dipendono dal tipo di venditore e cambiano nel tempo, e il costo di spedizione dal corriere. Vanno
controllate sui siti dei canali prima del lancio e cambiate nelle tabelle `CANALI` e `SPEDIZIONI`.
Finché non sono verificate l'app deve presentare il netto come una stima.

Se la spedizione costa più del prezzo di una carta da pochi centesimi il netto è negativo:
non si arrotonda a zero, perché è proprio il dato utile ("non conviene vendere da sola").
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from app.prezzi.stima import Stima

CENTESIMO = Decimal("0.01")

CARTA_SINGOLA = "carta_singola"
SIGILLATO = "sigillato"
GRADATA = "gradata"


@dataclass(frozen=True)
class CanaleVendita:
    nome: str
    commissione_percentuale: Decimal  # es. Decimal("0.13") = 13% del prezzo pagato da chi compra
    commissione_fissa: Decimal = Decimal("0")  # in euro, per ordine
    tariffe_verificate: bool = False  # True solo dopo il controllo sul sito del canale
    spedizione: bool = True  # False per la vendita di persona: niente pacco da spedire


# DA VERIFICARE. Per ora si usa la parte alta della forbice 10-13% indicata nella card, così il
# netto è prudente: meglio sottostimare quello che si incassa che promettere troppo.
CANALI: dict[str, CanaleVendita] = {
    "ebay_it": CanaleVendita("eBay.it", Decimal("0.13"), Decimal("0.35")),
    "vinted_it": CanaleVendita("Vinted.it", Decimal("0.10")),
    "cardtrader": CanaleVendita("CardTrader", Decimal("0.10")),
    "di_persona": CanaleVendita(
        "Di persona / scambio", Decimal("0"), tariffe_verificate=True, spedizione=False
    ),
}

CANALE_PREDEFINITO = "ebay_it"

# Costo medio di spedizione per ordine, in euro. DA VERIFICARE con le tariffe dei corrieri.
SPEDIZIONI: dict[str, Decimal] = {
    CARTA_SINGOLA: Decimal("2.50"),  # busta tracciata, una o poche carte
    GRADATA: Decimal("5.50"),  # slab: pacco piccolo e protetto
    SIGILLATO: Decimal("6.50"),  # box, bustine, mazzi
}


class ErroreRicavo(ValueError):
    """Canale o tipo di prodotto sconosciuto, o valori non validi."""


@dataclass(frozen=True)
class RicavoNetto:
    lordo: Decimal  # quanto paga chi compra
    commissione: Decimal
    spedizione: Decimal  # la parte di spedizione a carico di questa carta
    netto: Decimal  # può essere negativo
    canale: str
    tipo_prodotto: str
    tariffe_verificate: bool

    @property
    def trattenuta_percentuale(self) -> float:
        """Quota del prezzo che se ne va in commissione e spedizione (oltre 1 = si perde)."""
        return float((self.lordo - self.netto) / self.lordo) if self.lordo > 0 else 0.0

    @property
    def conviene(self) -> bool:
        return self.netto > 0


def _euro(valore: Decimal) -> Decimal:
    return valore.quantize(CENTESIMO, rounding=ROUND_HALF_EVEN)


def ricavo_netto(
    lordo: Decimal,
    *,
    canale: str = CANALE_PREDEFINITO,
    tipo_prodotto: str = CARTA_SINGOLA,
    carte_per_spedizione: int = 1,
) -> RicavoNetto:
    """Quanto si incassa vendendo a `lordo` euro su un canale.

    `carte_per_spedizione`: quante carte viaggiano nello stesso ordine. La spedizione e la
    commissione fissa si dividono tra loro, quindi vendere più carte insieme costa meno ciascuna.
    """
    if canale not in CANALI:
        raise ErroreRicavo(f"Canale sconosciuto: {canale!r} (ci sono: {', '.join(CANALI)})")
    if tipo_prodotto not in SPEDIZIONI:
        raise ErroreRicavo(
            f"Tipo di prodotto sconosciuto: {tipo_prodotto!r} (ci sono: {', '.join(SPEDIZIONI)})"
        )
    if lordo < 0:
        raise ErroreRicavo("Il prezzo non può essere negativo")
    if carte_per_spedizione < 1:
        raise ErroreRicavo("Le carte per spedizione sono almeno una")

    tariffa = CANALI[canale]
    commissione = lordo * tariffa.commissione_percentuale + (
        tariffa.commissione_fissa / carte_per_spedizione
    )
    spedizione = (
        SPEDIZIONI[tipo_prodotto] / carte_per_spedizione if tariffa.spedizione else Decimal("0")
    )
    return RicavoNetto(
        lordo=_euro(lordo),
        commissione=_euro(commissione),
        spedizione=_euro(spedizione),
        netto=_euro(lordo - commissione - spedizione),
        canale=canale,
        tipo_prodotto=tipo_prodotto,
        tariffe_verificate=tariffa.tariffe_verificate,
    )


@dataclass(frozen=True)
class RicavoNettoStima:
    """Il netto della stima e della sua fascia: "stima 100 €, netto 83 € (fascia 76 - 90)"."""

    stima: RicavoNetto
    fascia_min: RicavoNetto
    fascia_max: RicavoNetto


def ricavo_netto_stima(
    stima: Stima,
    *,
    canale: str = CANALE_PREDEFINITO,
    tipo_prodotto: str = CARTA_SINGOLA,
    carte_per_spedizione: int = 1,
) -> RicavoNettoStima | None:
    """Il ricavo netto di una stima, o None se non c'è una stima."""
    if stima.valore is None or stima.fascia_min is None or stima.fascia_max is None:
        return None

    def netto(prezzo: Decimal) -> RicavoNetto:
        return ricavo_netto(
            prezzo,
            canale=canale,
            tipo_prodotto=tipo_prodotto,
            carte_per_spedizione=carte_per_spedizione,
        )

    return RicavoNettoStima(
        stima=netto(stima.valore),
        fascia_min=netto(stima.fascia_min),
        fascia_max=netto(stima.fascia_max),
    )
