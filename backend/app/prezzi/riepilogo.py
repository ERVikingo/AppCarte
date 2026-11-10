"""Riepilogo delle offerte di una carta per lingua e condizione: prezzo di mercato, minimo,
mediana e massimo.

Il **prezzo di mercato** è quello che si mostra come "vale oggi": la mediana delle 3 offerte
più basse. Le offerte sono prezzi richiesti: chi compra prende le più economiche, quelle care
restano invendute. Con poche offerte sparse la mediana di tutte sale troppo (Sogeking OP03-122a
inglese, 28/10/2026: offerte da 20,16 € a 90,64 €, mediana 35,52 €, mercato vero sui 20-22 €).
La mediana delle 3 più basse, e non la media, perché un'offerta assurda non la sposta: su
CardTrader ci sono offerte "parcheggiate" a 10.000 €, e con 3 offerte [0,11 · 0,34 · 10.000] la
media darebbe 3.333 €. La mediana di tutte le offerte resta salvata come estremo alto della
fascia.
"""

import statistics
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

CENTESIMO = Decimal("0.01")
OFFERTE_PER_IL_MERCATO = 3
# Stanno nelle offerte della stessa carta ma costano altro: una prima edizione del Set Base vale
# anche 10 volte la normale, una reverse holo di Paldean Fates il doppio. Non fanno il suo prezzo.
_VARIANTI_A_PARTE = ("first_edition", "pokemon_reverse", "signed", "altered")
_PROPRIETA_FOIL = "lorcana_foil"


@dataclass(frozen=True)
class RiepilogoPrezzo:
    lingua_fonte: str  # come la scrive la fonte (es. "jp")
    condizione_originale: str  # come la scrive la fonte (es. "Near Mint"), "" se non indicata
    n_offerte: int
    minimo: Decimal
    mediana: Decimal
    massimo: Decimal
    mercato: Decimal  # mediana delle 3 offerte più basse: il valore da mostrare


def prezzo_di_mercato(prezzi: list[Decimal]) -> Decimal:
    """Mediana delle 3 offerte più basse. Con 2 sole offerte, se una costa più del doppio
    dell'altra vale la più bassa (la media sarebbe un prezzo che nessuno chiede)."""
    piu_basse = sorted(prezzi)[:OFFERTE_PER_IL_MERCATO]
    if len(piu_basse) == 2 and piu_basse[1] > piu_basse[0] * 2:
        valore = piu_basse[0]
    else:
        valore = Decimal(statistics.median(piu_basse))
    return valore.quantize(CENTESIMO, rounding=ROUND_HALF_EVEN)


def _lingua(proprieta: dict) -> str | None:
    return next((v for k, v in proprieta.items() if k.endswith("language")), None)


def variante_a_parte(proprieta: dict) -> bool:
    """True se l'offerta è una variante con un altro prezzo (prima edizione, reverse...)."""
    return any(proprieta.get(chiave) is True for chiave in _VARIANTI_A_PARTE)


def foil_a_parte(blueprint: dict) -> bool:
    """True se di questa carta di Lorcana esistono sia la normale sia la foil.

    La foil costa anche il triplo (Donald Duck Pie Slinger, Shimmering Skies, 04/11/2026: 1,27 € la
    normale, 4,22 € la foil) e ha un prezzo suo (PrezzoFoil). Enchanted, Epic, Iconic e quasi tutte
    le promo invece esistono solo foil: CardTrader non offre la scelta (o la propone già attiva) e
    la foil è la carta, altrimenti le più care resterebbero senza prezzo.
    """
    scelta = next(
        (p for p in blueprint.get("editable_properties") or [] if p.get("name") == _PROPRIETA_FOIL),
        None,
    )
    return scelta is not None and str(scelta.get("default_value")).lower() != "true"


def separa_foil(offerte: list[dict]) -> tuple[list[dict], list[dict]]:
    """Le offerte della carta normale e quelle della foil."""
    foil = [o for o in offerte if (o.get("properties_hash") or {}).get(_PROPRIETA_FOIL) is True]
    normali = [
        o for o in offerte if (o.get("properties_hash") or {}).get(_PROPRIETA_FOIL) is not True
    ]
    return normali, foil


def riepiloga_offerte(offerte: list[dict]) -> list[RiepilogoPrezzo]:
    """Raggruppa le offerte per lingua e condizione e ne calcola il riepilogo.

    Sono escluse le carte gradate, i bundle (più copie in un'offerta), i prezzi non in euro e le
    varianti con un altro prezzo (prima edizione, reverse holo, firmate, alterate).
    """
    gruppi: dict[tuple[str, str], list[Decimal]] = {}
    for offerta in offerte:
        if offerta.get("graded") or (offerta.get("bundle_size") or 1) != 1:
            continue
        prezzo = offerta.get("price") or {}
        if prezzo.get("currency") != "EUR" or prezzo.get("cents") is None:
            continue
        proprieta = offerta.get("properties_hash") or {}
        lingua = _lingua(proprieta)
        if not lingua or variante_a_parte(proprieta):
            continue
        chiave = (lingua, proprieta.get("condition") or "")
        gruppi.setdefault(chiave, []).append(Decimal(prezzo["cents"]) / 100)

    riepiloghi = []
    for (lingua, condizione), prezzi in sorted(gruppi.items()):
        riepiloghi.append(
            RiepilogoPrezzo(
                lingua_fonte=lingua,
                condizione_originale=condizione,
                n_offerte=len(prezzi),
                minimo=min(prezzi).quantize(CENTESIMO),
                mediana=Decimal(statistics.median(prezzi)).quantize(
                    CENTESIMO, rounding=ROUND_HALF_EVEN
                ),
                massimo=max(prezzi).quantize(CENTESIMO),
                mercato=prezzo_di_mercato(prezzi),
            )
        )
    return riepiloghi
