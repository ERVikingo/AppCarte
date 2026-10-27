"""Ricavo netto: quanto resta in tasca vendendo a un certo prezzo.

Il prezzo della stima è quello che paga chi compra. Da lì si tolgono la commissione del canale
di vendita e, se la paga chi vende, la spedizione: il resto è il ricavo netto potenziale.

    netto = lordo - lordo * commissione% - commissione fissa - spedizione

**Commissioni** (controllate sui siti ufficiali il 27 ottobre 2026, vedi `CANALI`): su eBay.it i
venditori privati con indirizzo in Italia e su Vinted chi vende non paga commissioni; su
CardTrader sì. Le tariffe cambiano nel tempo e quelle dei venditori professionali sono diverse:
vanno ricontrollate prima del lancio. Dove `tariffe_verificate` è False il netto è solo una stima.

**Spedizione**: su Vinted, eBay e CardTrader di solito la paga chi compra, quindi di default non si
toglie (`spedizione_a_carico_venditore=False`). Si toglie quando il venditore la offre gratis o la
paga lui. I costi in `SPEDIZIONI` sono stime da verificare con le tariffe dei corrieri.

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
    commissione_percentuale: Decimal  # es. Decimal("0.053") = 5,3% del prezzo pagato da chi compra
    commissione_fissa: Decimal = Decimal("0")  # in euro, per ordine
    tariffe_verificate: bool = False  # True solo se confermate da una pagina ufficiale del canale
    spedizione: bool = True  # False per la vendita di persona: niente pacco da spedire
    fonte: str = ""  # dove sono scritte le tariffe, per ricontrollarle


CANALI: dict[str, CanaleVendita] = {
    # Privati con indirizzo registrato nel SEE: nessuna commissione per transazione né tariffa fissa
    # per ordine (pagina "aggiornata il 1° settembre 2026"). Restano costi opzionali (inserzioni
    # oltre 150 al mese 0,35 €, prezzo di riserva...). I venditori professionali pagano altro.
    "ebay_it": CanaleVendita(
        "eBay.it (venditore privato)",
        Decimal("0"),
        tariffe_verificate=True,
        fonte="https://www.ebay.it/help/selling/fees-credits-invoices/"
        "servizi-di-pagamento-tariffe-per-venditori-non-professionali?id=4822",
    ),
    # Vendere è gratuito e il venditore riceve il prezzo intero: la commissione la paga chi compra.
    "vinted_it": CanaleVendita(
        "Vinted.it",
        Decimal("0"),
        tariffe_verificate=True,
        fonte="https://www.vinted.com/help/373-vendere-su-vinted-e-gratuito",
    ),
    # Venditori UE: 5% sulle vendite dirette e 7% su CardTrader Zero per gli abbonamenti fino a
    # marzo 2026, 5,3% e 7,3% da marzo 2026. Non so quale valga per il tuo account: si usa il più
    # alto (prudente). NON confermato: la pagina ufficiale non era leggibile (403), il dato viene
    # da un riepilogo di ricerca. Da ricontrollare su static.cardtrader.com.
    "cardtrader": CanaleVendita(
        "CardTrader (vendita diretta)",
        Decimal("0.053"),
        fonte="https://static.cardtrader.com/en/pages/payments-fees-and-refunds",
    ),
    "cardtrader_zero": CanaleVendita(
        "CardTrader Zero",
        Decimal("0.073"),
        fonte="https://static.cardtrader.com/en/pages/payments-fees-and-refunds",
    ),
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
    spedizione_a_carico_venditore: bool = False,
) -> RicavoNetto:
    """Quanto si incassa vendendo a `lordo` euro su un canale.

    `spedizione_a_carico_venditore`: True se la spedizione la paga chi vende (spedizione gratuita
    per chi compra): allora si toglie il costo di `SPEDIZIONI`. Di default la paga chi compra.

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
    spedizione = Decimal("0")
    if spedizione_a_carico_venditore and tariffa.spedizione:
        spedizione = SPEDIZIONI[tipo_prodotto] / carte_per_spedizione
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
    spedizione_a_carico_venditore: bool = False,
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
            spedizione_a_carico_venditore=spedizione_a_carico_venditore,
        )

    return RicavoNettoStima(
        stima=netto(stima.valore),
        fascia_min=netto(stima.fascia_min),
        fascia_max=netto(stima.fascia_max),
    )
