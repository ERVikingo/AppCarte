"""Cosa si capisce dal titolo di un annuncio: codice carta, lingua e se è rumore.

Qui non si decide quale stampa precisa è la carta (molte carte condividono il codice con le
versioni Alternate Art o le ristampe): si estrae il codice e si dice se l'annuncio conta come una
singola carta. La scelta della stampa esatta è in stampe.py.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field

from app.domain.regole import normalizza_testo, regole

# Prefissi dei codici One Piece con numero di set: OP01, EB01, PRB01, ST01.
# I promo "P-001" non hanno numero di set e sono troppo ambigui per essere letti dal titolo.
# Si accettano anche i trattini con spazi ("Op01 - 077") e una lettera finale ("op01-051a"):
# la lettera indica la stampa e per ora si ignora.
_CODICE = re.compile(
    r"\b(op|eb|prb|st)[\s\-–]{0,2}(\d{1,2})[\s\-–]{1,3}(\d{3})(?!\d)", re.IGNORECASE
)
# Numero di carta senza lo zero iniziale ("OP01-24"): solo con il trattino attaccato, perché
# "op01 24" potrebbe essere qualunque cosa
_CODICE_CORTO = re.compile(
    r"\b(op|eb|prb|st)[\s\-–]{0,2}(\d{1,2})-(\d{2})(?![\d.,])", re.IGNORECASE
)

# Promo senza set: "P-041", "p041". Serve il trattino o nessuno spazio, "P 100" no
_CODICE_PROMO = re.compile(r"\bp-?(\d{3})(?![\d.,])", re.IGNORECASE)

# Motivi per cui un annuncio non è "una carta singola", in ordine di controllo.
# Ogni voce: (motivo, espressione sul titolo normalizzato, cioè minuscolo e senza accenti)
_MOTIVI: list[tuple[str, re.Pattern[str]]] = [
    (
        "altro_gioco",
        re.compile(
            r"\b(pokemon|lorcana|yu ?gi ?oh|yugioh|dragon ?ball|magic|mtg|digimon|naruto|"
            r"star wars|weiss|union arena)\b"
        ),
    ),
    (
        "falsa",
        re.compile(
            r"\b(proxy|proxies|fake|falsa|false|replica|riproduzione|custom|non originale|"
            r"stampa fan|fan ?made)\b"
        ),
    ),
    (
        # Le carte DON!! (anche "DON!! Gold") hanno a volte l'illustrazione di un personaggio e
        # il venditore scrive il codice della carta: non sono quella carta. Attenzione ai nomi
        # veri: Don Quijote Rosinante, Don Krieg, Don Chinjao, Don Sai
        "carta_don",
        re.compile(
            r"\bdon (gold|card|cards|carta|carte|cartes|karte|foil|prb ?\d+|op ?\d+|eb ?\d+)\b|"
            r"\b(gold|carta|carte|cartes|card|cards) don\b|"
            r"^don\b(?! (quijote|quixote|krieg|chinjao|sai|accino))"
        ),
    ),
    (
        "gradata",
        # anche "psa10" attaccato; Akatsu, Nova, CCC sono enti di gradazione europei;
        # "grade9" viene da "gradé9.5"
        re.compile(
            r"\b(psa|bgs|cgc|pca|ccc|ccg)\s?\d{0,2}\b|\bgrade\d|"
            r"\b(graded|grading|gradata|gradate|gradee?|graad|slab|slabbed|akatsu|nova|"
            r"collect ?aura|gem mint|gem mt|perfect 10|beckett|ai ?grading|vertex|pristine|"
            r"gradeada|gradeado|graduada|graduata|graduato|note 10)\b|"
            # sigle corte: solo con il voto subito dopo ("CA 10", "NXR 9.5", "Ace 9"), perché
            # da sole sono anche parole o nomi (Portgas D. Ace)
            r"\b(ca|nxr|pcg|sgc|tag|gma|hga|ags|mnt|ace|egs|pg)\s?(10|9 5|9|8 5|8)\b"
        ),
    ),
    (
        "prodotto_sigillato",
        re.compile(
            # "Box Topper" è una versione di carta, non un prodotto sigillato
            r"\b(box(?! topper)|display|booster|bustina|bustine|busta|buste|case|starter deck|"
            r"mazzo|deck|blister|sigillat[oai]|sealed|tin|premium card collection)\b"
        ),
    ),
    (
        "accessorio",
        re.compile(
            r"\b(sleeves?|bustine protettive|playmat|tappetino|raccoglitore|classificatore|album|"
            r"binder|portfolio|toploader|dadi|dice|gettoni|shikishi|quadro|poster|peluche|"
            r"action figure|figure|gadget|panel)\b|"
            # Custodie con l'immagine della carta ("Custodia con Artwork Esteso per Carte"): non
            # sono carte. "in custodia rigida" accanto a una carta vera non deve scartarla
            r"\bcustodi[ae]\s+(?:\w+\s+){0,2}(?:estes[aeio]|per carte)\b"
        ),
    ),
    (
        # Una rivista con la promo dentro ("Weekly Shonen Jump N.33 2026 + Promo Luffy P-159"):
        # il prezzo è della rivista, non della carta (validazione prezzi, 30/10/2026). Il nome
        # della rivista da solo è anche la versione della carta ("Luffy Saikyo Jump promo"):
        # conta solo con il numero dell'uscita, o con "rivista"/"magazine" scritto.
        "rivista",
        re.compile(
            r"\b(rivista|riviste|magazine|magazines|revista|zeitschrift)\b|"
            r"\bjump (n|no|nr|num|numero|vol|issue) ?\d{1,3}\b"
        ),
    ),
    (
        "lotto",
        re.compile(
            r"\b(lotto|lotti|lot|stock|collezione|set completo|playset|bulk|bundle|carte varie|"
            r"carte miste|mix|completo|completa|complete|"
            # "Saturn et autres", "Luffy e altre carte": più carte nello stesso annuncio
            r"et autres|e altre|e altri|and more|and others|y mas|und mehr|varie)\b"
        ),
    ),
]

_DON_ESCLAMATIVO = re.compile(r"\bdon\s*!", re.IGNORECASE)

# Quantità: "x2", "2x", "x 10", "4 pezzi", "3 copie"
_QUANTITA = [
    re.compile(r"\bx\s?(\d{1,3})\b"),
    re.compile(r"\b(\d{1,3})\s?x\b"),
    re.compile(r"\b(\d{1,3})\s?(?:pezzi|copie|carte|cards|cartes|cartas|karten|stuck)\b"),
]


@dataclass(frozen=True)
class Analisi:
    codici: list[str] = field(default_factory=list)
    codice: str | None = None  # il codice se è uno solo
    lingua: str | None = None  # codice nostro (en, ja, fr...), se si capisce
    scartato_motivo: str | None = None  # perché non conta come singola carta


def estrai_codici(titolo: str) -> list[str]:
    """I codici carta nel titolo, normalizzati: "Op01 051" e "op1-051" diventano "OP01-051"."""
    visti: list[str] = []
    for prefisso, numero_set, numero in _CODICE.findall(titolo) + _CODICE_CORTO.findall(titolo):
        codice = f"{prefisso.upper()}{int(numero_set):02d}-{int(numero):03d}"
        if codice not in visti:
            visti.append(codice)
    if not visti:
        # le promo "P-041" si leggono solo se non c'è un altro codice ("EB04-007 / P107")
        for numero in _CODICE_PROMO.findall(titolo):
            if f"P-{numero}" not in visti:
                visti.append(f"P-{numero}")
    return visti


# Indizi sulla versione di carta, per mostrare accanto agli annunci. Non decidono l'abbinamento.
_INDIZI_VERSIONE: list[tuple[str, re.Pattern[str]]] = [
    ("alt art", re.compile(r"\b(alt(?:ernat[a-z]*)?(?: art)?|aa|parallel[a-z]*|v ?2)\b")),
    ("manga", re.compile(r"\bmanga\b")),
    ("wanted", re.compile(r"\bwanted\b")),
    ("SP", re.compile(r"\bsp\b")),
    ("SEC", re.compile(r"\b(sec|secret)\b")),
    ("full art", re.compile(r"\bfull ?art\b")),
    ("box topper", re.compile(r"\bbox ?topper\b")),
    ("For Asia", re.compile(r"\bfor asia\b")),
    ("pre-errata", re.compile(r"\bpre ?errata\b")),
    ("promo", re.compile(r"\bpromo\b")),
    ("ristampa", re.compile(r"\b(reprint|ristampa)\b")),
]


def indizi_versione(titolo: str) -> list[str]:
    """Parole del titolo che fanno pensare a una versione particolare (alt art, wanted...)."""
    norm = normalizza_testo(titolo)
    return [nome for nome, modello in _INDIZI_VERSIONE if modello.search(norm)]


def _quantita(titolo_norm: str) -> int:
    massima = 1
    for modello in _QUANTITA:
        for trovato in modello.findall(titolo_norm):
            massima = max(massima, int(trovato))
    return massima


def motivo_di_scarto(titolo: str, codici: list[str] | None = None) -> str | None:
    """Perché l'annuncio non è una carta singola (lotto, gradata, falsa...), oppure None."""
    norm = normalizza_testo(titolo)
    if _DON_ESCLAMATIVO.search(titolo):
        return "carta_don"  # "DON!!" con i punti esclamativi, che il testo normalizzato perde
    for motivo, modello in _MOTIVI:
        if modello.search(norm):
            return motivo
    if _quantita(norm) >= 2:
        return "lotto"
    if len(codici if codici is not None else estrai_codici(titolo)) >= 2:
        return "lotto"  # più carte diverse nello stesso annuncio
    return None


def analizza_titolo(titolo: str, lingua_da: Callable[[str], str | None] | None = None) -> Analisi:
    codici = estrai_codici(titolo)
    r = regole()
    lingua = (lingua_da or (lambda t: r.riconosci_lingua(t).codice))(titolo)
    return Analisi(
        codici=codici,
        codice=codici[0] if len(codici) == 1 else None,
        lingua=lingua,
        scartato_motivo=motivo_di_scarto(titolo, codici),
    )
