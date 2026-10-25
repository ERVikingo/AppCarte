"""Riepilogo delle offerte di una carta: minimo, mediana e massimo per lingua e condizione.

Per ora è un riepilogo semplice, non la stima finale. Lo scarto degli outlier e il calcolo del
prezzo da mostrare sono compito del motore di stima.
"""

import statistics
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

CENTESIMO = Decimal("0.01")


@dataclass(frozen=True)
class RiepilogoPrezzo:
    lingua_fonte: str  # come la scrive la fonte (es. "jp")
    condizione_originale: str  # come la scrive la fonte (es. "Near Mint"), "" se non indicata
    n_offerte: int
    minimo: Decimal
    mediana: Decimal
    massimo: Decimal


def _lingua(proprieta: dict) -> str | None:
    return next((v for k, v in proprieta.items() if k.endswith("language")), None)


def riepiloga_offerte(offerte: list[dict]) -> list[RiepilogoPrezzo]:
    """Raggruppa le offerte per lingua e condizione e ne calcola il riepilogo.

    Sono escluse le carte gradate, i bundle (più copie in un'offerta) e i prezzi non in euro.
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
        if not lingua:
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
            )
        )
    return riepiloghi
