"""Valore, costo e profitto/perdita latente di un portafoglio.

Il calcolo è fatto di funzioni pure (niente database): ricevono le posizioni e i prezzi di
riferimento e restituiscono i numeri. Così si prova facilmente e si capisce cosa succede.

Regole:

- **Copie in portafoglio** = copie acquistate meno quelle già vendute. Le posizioni vendute del
  tutto non contano.
- **Costo** delle copie rimaste = costo per copia x copie rimaste, più la parte di spese
  accessorie che spetta a quelle copie (le spese sono per tutto l'acquisto: si dividono in
  proporzione alle copie).
- **Valore** = prezzo di riferimento x copie rimaste. Il prezzo di riferimento è la mediana delle
  offerte CardTrader per la stessa carta, lingua e condizione (non è ancora la "stima" finale del
  motore di stima: gli outlier non sono scartati, ma la mediana li regge).
- **Non si inventano prezzi.** Se per quella carta, lingua e condizione non c'è nessun prezzo la
  posizione resta fuori dal valore e dal confronto, e viene segnalata. Se la condizione non è
  indicata si usa Near Mint, segnalandolo.
- **Il profitto latente confronta il valore con il costo delle SOLE posizioni valutate.**
  Altrimenti una posizione senza prezzo farebbe sembrare il portafoglio in perdita.
- **Al netto delle commissioni**: il valore si riduce di una percentuale di commissione di vendita
  (stima, da verificare per eBay e Vinted). La spedizione non è compresa.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal

CENTESIMO = Decimal("0.01")
DECIMO = Decimal("0.1")

# Stima prudente della commissione di vendita. DA VERIFICARE per eBay.it e Vinted.it.
COMMISSIONE_PREDEFINITA = Decimal("0.10")

CONDIZIONE_IPOTIZZATA = "NM"

# Quante offerte servono perché il prezzo sia affidabile
SOGLIA_AFFIDABILITA_ALTA = 10
SOGLIA_AFFIDABILITA_MEDIA = 3

# Un prezzo più vecchio di così, rispetto al più recente, viene segnalato come "datato"
GIORNI_PER_PREZZO_DATATO = 3

AVVISO_SENZA_PREZZO = "senza_prezzo"
AVVISO_CONDIZIONE_IPOTIZZATA = "condizione_ipotizzata"
AVVISO_POCHE_OFFERTE = "poche_offerte"
AVVISO_PREZZO_DATATO = "prezzo_datato"


def arrotonda(valore: Decimal) -> Decimal:
    return valore.quantize(CENTESIMO, rounding=ROUND_HALF_EVEN)


def percentuale(parte: Decimal, base: Decimal) -> Decimal | None:
    """`parte` in percentuale di `base`, con un decimale. None se la base è zero."""
    if base == 0:
        return None
    return (parte / base * 100).quantize(DECIMO, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True)
class PosizioneAperta:
    """Un acquisto, con quante copie ne sono state vendute."""

    id: int
    carta_id: int
    codice: str
    nome: str
    quantita: int
    vendute: int
    lingua: str
    condizione: str | None
    costo_unitario: Decimal
    spese: Decimal
    # Carta gradata: "PSA 9", "BGS 9.5". Ha prezzi suoi (PrezzoGradata), mai quelli della raw.
    grading: str | None = None
    # Prodotto sigillato (bustina, box...): nuovo per definizione, la condizione non conta.
    sigillato: bool = False
    # La versione foil di una carta che esiste anche normale: ha prezzi suoi (PrezzoFoil).
    foil: bool = False

    @property
    def copie(self) -> int:
        return max(self.quantita - self.vendute, 0)


@dataclass(frozen=True)
class PrezzoRiferimento:
    valore: Decimal  # prezzo di mercato del giorno (vedi PrezzoGiornaliero.valore)
    n_offerte: int
    data: date


# (carta_id, lingua, condizione) oppure, per le gradate, (carta_id, lingua, "PSA 9"): la società e
# il voto stanno dove di solito sta la condizione, e hanno sempre uno spazio. Per le foil,
# (carta_id, lingua, "NM foil").
ChiavePrezzo = tuple[int, str, str]
_FINE_FOIL = " foil"


def condizione_foil(condizione: str) -> str:
    return condizione + _FINE_FOIL


def e_foil(chiave: ChiavePrezzo) -> bool:
    return chiave[2].endswith(_FINE_FOIL)


def e_gradata(chiave: ChiavePrezzo) -> bool:
    return " " in chiave[2] and not e_foil(chiave)


@dataclass
class RigaValore:
    posizione_id: int
    carta_id: int
    codice: str
    nome: str
    copie: int
    lingua: str
    condizione: str | None  # quella indicata dall'utente
    condizione_usata: str  # quella con cui si è cercato il prezzo
    costo: Decimal  # costo delle copie rimaste, spese comprese
    prezzo_unitario: Decimal | None = None
    n_offerte: int | None = None
    data_prezzo: date | None = None
    affidabilita: str | None = None  # alta, media, bassa
    valore: Decimal | None = None
    profitto: Decimal | None = None
    profitto_percentuale: Decimal | None = None
    avvisi: list[str] = field(default_factory=list)


@dataclass
class Riepilogo:
    commissione: Decimal
    n_posizioni: int = 0
    n_copie: int = 0
    n_senza_prezzo: int = 0
    costo_totale: Decimal = Decimal("0")
    costo_valutato: Decimal = Decimal("0")
    costo_senza_prezzo: Decimal = Decimal("0")
    valore_totale: Decimal = Decimal("0")
    profitto_latente: Decimal = Decimal("0")
    profitto_latente_percentuale: Decimal | None = None
    valore_netto: Decimal = Decimal("0")
    profitto_latente_netto: Decimal = Decimal("0")
    profitto_latente_netto_percentuale: Decimal | None = None
    data_prezzo_piu_recente: date | None = None
    righe: list[RigaValore] = field(default_factory=list)


def costo_residuo(posizione: PosizioneAperta) -> Decimal:
    """Costo delle copie rimaste, con la quota di spese che spetta a loro."""
    copie = posizione.copie
    if copie == 0:
        return Decimal("0")
    quota_spese = posizione.spese * copie / posizione.quantita
    return arrotonda(posizione.costo_unitario * copie + quota_spese)


def chiave_prezzo(posizione: PosizioneAperta) -> ChiavePrezzo:
    if posizione.grading:
        return (posizione.carta_id, posizione.lingua, posizione.grading)
    # Un sigillato è nuovo: si cerca sempre il prezzo "NM" con cui lo importiamo.
    if posizione.sigillato:
        return (posizione.carta_id, posizione.lingua, CONDIZIONE_IPOTIZZATA)
    condizione = posizione.condizione or CONDIZIONE_IPOTIZZATA
    if posizione.foil:
        condizione = condizione_foil(condizione)
    return (posizione.carta_id, posizione.lingua, condizione)


def affidabilita(n_offerte: int) -> str:
    if n_offerte >= SOGLIA_AFFIDABILITA_ALTA:
        return "alta"
    if n_offerte >= SOGLIA_AFFIDABILITA_MEDIA:
        return "media"
    return "bassa"


def valuta_posizione(
    posizione: PosizioneAperta,
    prezzi: dict[ChiavePrezzo, PrezzoRiferimento],
    data_piu_recente: date | None,
) -> RigaValore:
    chiave = chiave_prezzo(posizione)
    riga = RigaValore(
        posizione_id=posizione.id,
        carta_id=posizione.carta_id,
        codice=posizione.codice,
        nome=posizione.nome,
        copie=posizione.copie,
        lingua=posizione.lingua,
        condizione=posizione.condizione,
        condizione_usata=chiave[2],
        costo=costo_residuo(posizione),
    )
    if posizione.condizione is None and not posizione.sigillato and not posizione.grading:
        riga.avvisi.append(AVVISO_CONDIZIONE_IPOTIZZATA)

    prezzo = prezzi.get(chiave)
    if prezzo is None:
        riga.avvisi.append(AVVISO_SENZA_PREZZO)
        return riga

    riga.prezzo_unitario = prezzo.valore
    riga.n_offerte = prezzo.n_offerte
    riga.data_prezzo = prezzo.data
    riga.affidabilita = affidabilita(prezzo.n_offerte)
    riga.valore = arrotonda(prezzo.valore * posizione.copie)
    riga.profitto = riga.valore - riga.costo
    riga.profitto_percentuale = percentuale(riga.profitto, riga.costo)
    if riga.affidabilita == "bassa":
        riga.avvisi.append(AVVISO_POCHE_OFFERTE)
    if data_piu_recente and prezzo.data < data_piu_recente - timedelta(
        days=GIORNI_PER_PREZZO_DATATO
    ):
        riga.avvisi.append(AVVISO_PREZZO_DATATO)
    return riga


def calcola_riepilogo(
    posizioni: list[PosizioneAperta],
    prezzi: dict[ChiavePrezzo, PrezzoRiferimento],
    commissione: Decimal = COMMISSIONE_PREDEFINITA,
) -> Riepilogo:
    """Valore, costo e profitto latente di tutte le posizioni con almeno una copia rimasta."""
    aperte = [p for p in posizioni if p.copie > 0]
    date_prezzi = [p.data for p in prezzi.values()]
    piu_recente = max(date_prezzi) if date_prezzi else None

    riepilogo = Riepilogo(commissione=commissione, data_prezzo_piu_recente=piu_recente)
    righe = [valuta_posizione(p, prezzi, piu_recente) for p in aperte]

    riepilogo.n_posizioni = len(righe)
    riepilogo.n_copie = sum(r.copie for r in righe)
    for riga in righe:
        riepilogo.costo_totale += riga.costo
        if riga.valore is None:
            riepilogo.n_senza_prezzo += 1
            riepilogo.costo_senza_prezzo += riga.costo
        else:
            riepilogo.costo_valutato += riga.costo
            riepilogo.valore_totale += riga.valore

    riepilogo.profitto_latente = riepilogo.valore_totale - riepilogo.costo_valutato
    riepilogo.profitto_latente_percentuale = percentuale(
        riepilogo.profitto_latente, riepilogo.costo_valutato
    )
    riepilogo.valore_netto = arrotonda(riepilogo.valore_totale * (1 - commissione))
    riepilogo.profitto_latente_netto = riepilogo.valore_netto - riepilogo.costo_valutato
    riepilogo.profitto_latente_netto_percentuale = percentuale(
        riepilogo.profitto_latente_netto, riepilogo.costo_valutato
    )

    # Prima le posizioni che valgono di più; quelle senza prezzo in fondo
    riepilogo.righe = sorted(
        righe, key=lambda r: (r.valore is None, -(r.valore or Decimal("0")), r.posizione_id)
    )
    return riepilogo


# ---- Vendite: profitto realizzato ----


@dataclass(frozen=True)
class VenditaFatta:
    """Una vendita con i dati dell'acquisto da cui vengono le copie."""

    id: int
    quantita: int
    prezzo_unitario: Decimal
    spese: Decimal  # commissioni e spedizione a carico di chi vende, in totale
    quantita_acquistata: int
    costo_unitario: Decimal
    spese_acquisto: Decimal


@dataclass
class EsitoVendita:
    ricavo: Decimal  # prezzo x copie, prima delle spese
    spese: Decimal
    costo: Decimal  # costo delle copie vendute, con la loro quota di spese d'acquisto
    profitto: Decimal
    profitto_percentuale: Decimal | None


def esito_vendita(vendita: VenditaFatta) -> EsitoVendita:
    """Profitto realizzato = ricavo - spese di vendita - costo delle copie vendute."""
    ricavo = arrotonda(vendita.prezzo_unitario * vendita.quantita)
    quota_spese = vendita.spese_acquisto * vendita.quantita / vendita.quantita_acquistata
    costo = arrotonda(vendita.costo_unitario * vendita.quantita + quota_spese)
    profitto = ricavo - vendita.spese - costo
    return EsitoVendita(
        ricavo=ricavo,
        spese=vendita.spese,
        costo=costo,
        profitto=profitto,
        profitto_percentuale=percentuale(profitto, costo),
    )


@dataclass
class TotaleRealizzato:
    n_vendite: int
    n_copie: int
    ricavo: Decimal
    spese: Decimal
    costo: Decimal
    profitto: Decimal
    profitto_percentuale: Decimal | None


def totale_realizzato(esiti: list[tuple[int, EsitoVendita]]) -> TotaleRealizzato:
    """Somma gli esiti; ogni voce è (copie vendute, esito)."""
    ricavo = sum((e.ricavo for _, e in esiti), Decimal("0"))
    spese = sum((e.spese for _, e in esiti), Decimal("0"))
    costo = sum((e.costo for _, e in esiti), Decimal("0"))
    profitto = ricavo - spese - costo
    return TotaleRealizzato(
        n_vendite=len(esiti),
        n_copie=sum(copie for copie, _ in esiti),
        ricavo=ricavo,
        spese=spese,
        costo=costo,
        profitto=profitto,
        profitto_percentuale=percentuale(profitto, costo),
    )
