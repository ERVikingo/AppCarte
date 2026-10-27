"""Motore di stima: dalle offerte grezze di una carta al prezzo da mostrare.

È una funzione pura: stesse offerte, stessi pesi e stessa data di riferimento danno sempre la
stessa stima (niente casualità, niente orologio nascosto). Va chiamata una volta per ogni
combinazione di carta, lingua e condizione: mescolare lingue o condizioni diverse dà una stima
senza senso.

Passi:
  1. Normalizza: prezzo + spedizione (se nota) = costo per chi compra.
  2. Scarta le offerte non valide (prezzo zero o negativo) e gli outlier.
  3. Pesa le offerte rimaste: una vendita conclusa vale più di un annuncio in vendita, un'offerta
     italiana più di una estera, una recente più di una vecchia.
  4. La stima è la mediana pesata, con le stesse regole della mediana normale (con pesi uguali
     coincide con essa).
  5. La confronta con il prezzo di riferimento dell'API (CardTrader), se c'è.
  6. Calcola la fascia (dal quartile basso a quello alto delle offerte usate) e il livello di
     confidenza (alta, media, bassa) da numero di vendite, recenza e dispersione dei prezzi,
     con un messaggio in italiano per l'utente.

Gli outlier si cercano solo con abbastanza offerte (`minimo_per_outlier`): con tre prezzi non si
può dire quale sia "fuori".
"""

import math
import statistics
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal
from typing import TypeVar

CENTESIMO = Decimal("0.01")

Numero = TypeVar("Numero", int, float, Decimal)

STATO_VENDUTO = "venduto"
STATO_IN_VENDITA = "in_vendita"

# Motivi per cui un'offerta non entra nella stima
PREZZO_NON_VALIDO = "prezzo_non_valido"
OUTLIER = "outlier"


@dataclass(frozen=True)
class Offerta:
    """Un prezzo osservato per una carta (già in euro, già abbinato a lingua e condizione)."""

    prezzo: Decimal
    spedizione: Decimal | None = None  # None = non nota: conta solo il prezzo
    stato: str = STATO_IN_VENDITA  # "venduto" o "in_vendita"
    italiana: bool = False  # annuncio italiano con spedizione verso l'Italia
    data: date | None = None  # quando è stata vista o conclusa; None = età sconosciuta
    fonte: str = ""  # es. cardtrader, vinted_it, ebay_it: solo per il resoconto


@dataclass(frozen=True)
class PesiStima:
    """Parametri del motore. Si cambiano qui (e nei test), non dentro i calcoli."""

    peso_venduto: float = 3.0
    peso_in_vendita: float = 1.0
    moltiplicatore_italia: float = 1.5
    # Dopo questi giorni un'offerta pesa la metà; senza data pesa come una di età media
    emivita_giorni: float = 30.0
    giorni_senza_data: float = 30.0
    # Outlier: punteggio z modificato (su scala logaritmica) oltre il quale si scarta
    soglia_outlier: float = 3.5
    # Minimo per misurare la dispersione, così prezzi quasi uguali non fanno scartare tutto
    dispersione_minima: float = 0.05
    minimo_per_outlier: int = 5
    # Il prezzo di riferimento è "divergente" se la stima se ne allontana di oltre questa quota
    soglia_divergenza: float = 0.5
    # Fascia: dal quartile basso a quello alto delle offerte usate (pesate come la mediana)
    quantile_fascia: float = 0.25
    # Confidenza. Il campione conta le vendite concluse doppie: valgono di più degli annunci
    campione_buono: float = 12.0
    campione_sufficiente: float = 5.0
    # Fascia larga in rapporto alla stima: sotto la prima soglia i prezzi sono concordi
    larghezza_stretta: float = 0.25
    larghezza_media: float = 0.6
    # Una offerta è "recente" se ha al massimo questi giorni; servono almeno metà recenti
    giorni_recente: int = 30
    quota_recenti: float = 0.5
    # Sotto queste offerte usate la confidenza è sempre bassa, qualunque cosa dica il resto
    minimo_per_confidenza: int = 3


PESI_PREDEFINITI = PesiStima()

BASSA = "bassa"
MEDIA = "media"
ALTA = "alta"


@dataclass(frozen=True)
class Stima:
    valore: Decimal | None  # None se non c'è nessuna offerta utilizzabile
    n_offerte: int  # offerte ricevute
    n_usate: int  # offerte che hanno contato
    scartate: dict[str, int] = field(default_factory=dict)  # motivo -> quante
    n_vendute: int = 0  # tra quelle usate, le vendite concluse
    n_italiane: int = 0  # tra quelle usate, le italiane
    minimo: Decimal | None = None  # tra quelle usate
    massimo: Decimal | None = None
    riferimento: Decimal | None = None
    scostamento_riferimento: float | None = None  # (stima - riferimento) / riferimento
    divergente: bool = False  # la stima si allontana molto dal riferimento
    fascia_min: Decimal | None = None  # es. 92,00 in "100 € (fascia 92 - 108)"
    fascia_max: Decimal | None = None
    confidenza: str | None = None  # "alta", "media" o "bassa" (None se non c'è stima)
    messaggio: str = ""  # frase da mostrare all'utente, in italiano


def _euro(valore: Decimal) -> Decimal:
    return valore.quantize(CENTESIMO, rounding=ROUND_HALF_EVEN)


def costo_totale(offerta: Offerta) -> Decimal:
    """Prezzo più spedizione, se nota."""
    return offerta.prezzo + (offerta.spedizione or Decimal("0"))


def peso_offerta(offerta: Offerta, oggi: date, pesi: PesiStima = PESI_PREDEFINITI) -> float:
    """Quanto conta un'offerta nella mediana pesata."""
    peso = pesi.peso_venduto if offerta.stato == STATO_VENDUTO else pesi.peso_in_vendita
    if offerta.italiana:
        peso *= pesi.moltiplicatore_italia
    if offerta.data is None:
        eta = pesi.giorni_senza_data
    else:
        eta = max((oggi - offerta.data).days, 0)
    return peso * 0.5 ** (eta / pesi.emivita_giorni)


def mediana_pesata(valori_e_pesi: list[tuple[Numero, float]]) -> Numero:
    """Mediana con pesi. Con pesi uguali dà la mediana normale (media dei due centrali)."""
    ordinati = sorted(valori_e_pesi)
    totale = sum(p for _, p in ordinati)
    meta = totale / 2
    cumulato = 0.0
    for i, (valore, peso) in enumerate(ordinati):
        cumulato += peso
        if math.isclose(cumulato, meta, rel_tol=1e-9):
            # Esattamente a metà: come la mediana normale, media con il valore successivo
            return (valore + ordinati[i + 1][0]) / 2
        if cumulato > meta:
            return valore
    return ordinati[-1][0]


def quantile_pesato(valori_e_pesi: list[tuple[Numero, float]], quota: float) -> Numero:
    """Il primo valore (in ordine) che porta il peso cumulato ad almeno `quota` del totale."""
    ordinati = sorted(valori_e_pesi)
    obiettivo = sum(p for _, p in ordinati) * quota
    cumulato = 0.0
    for valore, peso in ordinati:
        cumulato += peso
        if cumulato >= obiettivo or math.isclose(cumulato, obiettivo, rel_tol=1e-9):
            return valore
    return ordinati[-1][0]


def _livello_confidenza(
    usate: list[tuple[Offerta, Decimal]],
    valore: Decimal,
    fascia: tuple[Decimal, Decimal],
    oggi: date,
    divergente: bool,
    pesi: PesiStima,
) -> str:
    """Alta, media o bassa da campione, recenza e dispersione (da 0 a 2 punti ciascuno)."""
    n_vendute = sum(1 for o, _ in usate if o.stato == STATO_VENDUTO)
    campione = len(usate) + n_vendute
    punti = (
        2 if campione >= pesi.campione_buono else 1 if campione >= pesi.campione_sufficiente else 0
    )

    recenti = sum(
        1 for o, _ in usate if o.data is not None and (oggi - o.data).days <= pesi.giorni_recente
    )
    punti += 2 if recenti / len(usate) >= pesi.quota_recenti else 0

    larghezza = float((fascia[1] - fascia[0]) / valore)
    punti += (
        2 if larghezza <= pesi.larghezza_stretta else 1 if larghezza <= pesi.larghezza_media else 0
    )

    # Troppo pochi dati o prezzi molto sparsi: bassa, qualunque cosa dica il resto
    if len(usate) < pesi.minimo_per_confidenza or larghezza > pesi.larghezza_media or punti <= 2:
        return BASSA
    # Per essere "alta" serve almeno una vendita conclusa: i soli annunci sono prezzi richiesti
    livello = ALTA if punti >= 5 and n_vendute > 0 else MEDIA
    # Se il riferimento dice tutt'altro, non ci si può fidare del tutto
    return MEDIA if divergente and livello == ALTA else livello


def _messaggio(
    livello: str,
    n_usate: int,
    n_vendute: int,
    sparsi: bool,
    divergente: bool,
) -> str:
    if livello == BASSA:
        base = f"Pochi dati ({_offerte(n_usate)}): la stima è solo indicativa."
    elif livello == MEDIA:
        base = f"Stima discreta, su {_offerte(n_usate)}."
    else:
        base = f"Stima affidabile, su {_offerte(n_usate)}."
    if n_vendute == 0:
        base += " Si basa solo su annunci in vendita, non su vendite concluse."
    if sparsi:
        base += " I prezzi sono molto sparsi."
    if divergente:
        base += " Si discosta molto dal prezzo di riferimento."
    return base


def _offerte(n: int) -> str:
    return "1 offerta" if n == 1 else f"{n} offerte"


def _indici_outlier(totali: list[Decimal], pesi: PesiStima) -> set[int]:
    """Posizioni dei prezzi troppo lontani dagli altri (in rapporto, non in euro)."""
    if len(totali) < pesi.minimo_per_outlier:
        return set()
    logaritmi = [math.log(float(t)) for t in totali]
    centro = statistics.median(logaritmi)
    mad = statistics.median(abs(x - centro) for x in logaritmi)
    scala = max(mad / 0.6745, pesi.dispersione_minima)
    return {i for i, x in enumerate(logaritmi) if abs(x - centro) / scala > pesi.soglia_outlier}


def stima_prezzo(
    offerte: list[Offerta],
    oggi: date,
    *,
    riferimento: Decimal | None = None,
    pesi: PesiStima = PESI_PREDEFINITI,
) -> Stima:
    """Stima il prezzo di una carta (in una lingua e condizione) dalle sue offerte."""
    scartate: Counter[str] = Counter()

    valide: list[tuple[Offerta, Decimal]] = []
    for offerta in offerte:
        totale = costo_totale(offerta)
        if offerta.prezzo <= 0 or totale <= 0:
            scartate[PREZZO_NON_VALIDO] += 1
        else:
            valide.append((offerta, totale))

    fuori = _indici_outlier([t for _, t in valide], pesi)
    usate = [coppia for i, coppia in enumerate(valide) if i not in fuori]
    if fuori:
        scartate[OUTLIER] += len(fuori)

    if not usate:
        return Stima(
            valore=None,
            n_offerte=len(offerte),
            n_usate=0,
            scartate=dict(scartate),
            messaggio="Nessuna offerta utilizzabile: stima non disponibile.",
        )

    pesate = [(t, peso_offerta(o, oggi, pesi)) for o, t in usate]
    valore = _euro(mediana_pesata(pesate))
    totali = [t for _, t in usate]
    # La fascia non può non contenere la stima (succede con la media dei due valori centrali)
    fascia = (
        min(_euro(quantile_pesato(pesate, pesi.quantile_fascia)), valore),
        max(_euro(quantile_pesato(pesate, 1 - pesi.quantile_fascia)), valore),
    )

    scostamento = None
    divergente = False
    if riferimento is not None and riferimento > 0:
        scostamento = float((valore - riferimento) / riferimento)
        divergente = abs(scostamento) > pesi.soglia_divergenza

    n_vendute = sum(1 for o, _ in usate if o.stato == STATO_VENDUTO)
    confidenza = _livello_confidenza(usate, valore, fascia, oggi, divergente, pesi)

    return Stima(
        valore=valore,
        fascia_min=fascia[0],
        fascia_max=fascia[1],
        confidenza=confidenza,
        messaggio=_messaggio(
            confidenza,
            len(usate),
            n_vendute,
            float((fascia[1] - fascia[0]) / valore) > pesi.larghezza_media,
            divergente,
        ),
        n_offerte=len(offerte),
        n_usate=len(usate),
        scartate=dict(scartate),
        n_vendute=n_vendute,
        n_italiane=sum(1 for o, _ in usate if o.italiana),
        minimo=_euro(min(totali)),
        massimo=_euro(max(totali)),
        riferimento=riferimento,
        scostamento_riferimento=scostamento,
        divergente=divergente,
    )
