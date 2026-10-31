"""Carte gradate: società e voto, e prezzi separati dalle carte raw.

Su CardTrader un'offerta ha il segno `graded`, ma la società e il voto non sono un campo: li
scrive il venditore nella descrizione ("PSA 9", "[PSA 9.0] ...", "BGS 9.5"). Si leggono da lì. Se
non si capisce (nessuna società che conosciamo, voto assente o strano, due voti diversi) l'offerta
non entra nei prezzi: meglio nessun prezzo che un prezzo di un altro voto. Il voto cambia di molto
il valore (un PSA 10 vale in genere molte volte un PSA 8).

I prezzi si riepilogano per lingua, società e voto con le stesse regole delle carte raw
(app/prezzi/riepilogo.py): minimo, mediana, massimo e prezzo di mercato.
"""

import re
import statistics
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal

from app.prezzi.riepilogo import CENTESIMO, prezzo_di_mercato, variante_a_parte

# Società di grading che riconosciamo (maiuscole). "AP" è Authentic Pro, "GRAAD" è olandese.
SOCIETA_GRADING = ("PSA", "BGS", "CGC", "SGC", "GRAAD", "AP")

VOTO_MINIMO = Decimal("1")
VOTO_MASSIMO = Decimal("10")

# Società e voto vicini, anche senza spazio ("PSA10") o con ":" e "-" ("BGS: 9.5"). Il voto è un
# numero intero o con .0/.5 (la virgola come separatore decimale vale come il punto).
_SOCIETA = "|".join(SOCIETA_GRADING)
_SCHEMA = re.compile(
    rf"(?<![A-Za-z0-9])({_SOCIETA})\s*[:\-]?\s*(10|[1-9])(?:[.,]([05]))?(?![0-9A-Za-z]|[.,][0-9])",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Grading:
    societa: str  # PSA, BGS...
    voto: Decimal  # 9, 9.5, 10

    @property
    def etichetta(self) -> str:
        return etichetta_grading(self.societa, self.voto)


def etichetta_grading(societa: str, voto: Decimal) -> str:
    """ "PSA 9", "BGS 9.5": il voto senza ".0" inutile."""
    numero = f"{voto:.1f}".removesuffix(".0")
    return f"{societa} {numero}"


def normalizza_voto(voto: Decimal) -> Decimal:
    return voto.quantize(Decimal("0.1"), rounding=ROUND_HALF_EVEN)


def voto_valido(voto: Decimal) -> bool:
    """Tra 1 e 10, a passi di mezzo punto."""
    return VOTO_MINIMO <= voto <= VOTO_MASSIMO and (voto * 2) == (voto * 2).to_integral_value()


def leggi_grading(descrizione: str | None) -> Grading | None:
    """Società e voto scritti nella descrizione dell'offerta, oppure None se non è chiaro."""
    trovati: set[tuple[str, Decimal]] = set()
    for societa, intero, decimale in _SCHEMA.findall(descrizione or ""):
        voto = Decimal(f"{intero}.{decimale or '0'}")
        if voto > VOTO_MASSIMO:  # "PSA 10.5" non esiste
            return None
        trovati.add((societa.upper(), normalizza_voto(voto)))
    # Due valutazioni diverse nello stesso testo ("PSA 9, prima BGS 8.5"): non si sa quale vale.
    if len(trovati) != 1:
        return None
    societa, voto = next(iter(trovati))
    return Grading(societa, voto)


@dataclass(frozen=True)
class RiepilogoGradata:
    lingua_fonte: str
    grading: Grading
    n_offerte: int
    minimo: Decimal
    mediana: Decimal
    massimo: Decimal
    mercato: Decimal


@dataclass
class EsitoGradate:
    riepiloghi: list[RiepilogoGradata]
    non_riconosciute: int  # offerte gradate di cui non si è capito società o voto


def _lingua(proprieta: dict) -> str | None:
    return next((v for k, v in proprieta.items() if k.endswith("language")), None)


def riepiloga_gradate(offerte: list[dict]) -> EsitoGradate:
    """Raggruppa le offerte GRADATE per lingua, società e voto e ne calcola il riepilogo."""
    gruppi: dict[tuple[str, Grading], list[Decimal]] = {}
    non_riconosciute = 0
    for offerta in offerte:
        if not offerta.get("graded") or (offerta.get("bundle_size") or 1) != 1:
            continue
        prezzo = offerta.get("price") or {}
        if prezzo.get("currency") != "EUR" or prezzo.get("cents") is None:
            continue
        proprieta = offerta.get("properties_hash") or {}
        lingua = _lingua(proprieta)
        grading = leggi_grading(offerta.get("description"))
        if not lingua or variante_a_parte(proprieta):
            continue
        if grading is None:
            non_riconosciute += 1
            continue
        gruppi.setdefault((lingua, grading), []).append(Decimal(prezzo["cents"]) / 100)

    riepiloghi = [
        RiepilogoGradata(
            lingua_fonte=lingua,
            grading=grading,
            n_offerte=len(prezzi),
            minimo=min(prezzi).quantize(CENTESIMO),
            mediana=Decimal(statistics.median(prezzi)).quantize(
                CENTESIMO, rounding=ROUND_HALF_EVEN
            ),
            massimo=max(prezzi).quantize(CENTESIMO),
            mercato=prezzo_di_mercato(prezzi),
        )
        for (lingua, grading), prezzi in sorted(
            gruppi.items(), key=lambda g: (g[0][0], g[0][1].societa, g[0][1].voto)
        )
    ]
    return EsitoGradate(riepiloghi=riepiloghi, non_riconosciute=non_riconosciute)
