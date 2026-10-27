"""Quale stampa precisa è la carta di un annuncio: risolve i falsi abbinamenti per codice.

Lo stesso codice (OP01-051) esiste in più stampe: base, Alternate Art, WANTED, Full Art,
pre-errata, promo, ristampe in altri set... e i prezzi cambiano anche di 100 volte. Il venditore
scrive il codice stampato sulla carta, uguale per tutte, e a volte una parola sulla versione.

Il metodo, in ordine:

1. Ogni stampa ha dei **tratti** ricavati dai dati di CardTrader (alt, manga, wanted, SP, set
   diverso da quello del codice, promo...).
2. Il titolo dà degli **indizi** (alt art, AA, parallel, V2, wanted, SP, pre errata, PRB01...).
3. Restano le stampe che hanno **tutti** i tratti indicati dal titolo e **nessun altro tratto
   distintivo** non detto. Senza indizi resta solo la stampa base del set del codice: è
   un'ipotesi ("presunta"), non una certezza.
4. Se resta una sola stampa, si controlla che il prezzo sia plausibile rispetto a CardTrader.
   Il prezzo serve **solo per scartare** (un annuncio a 90 € per una stampa da 1 € è quasi
   certamente un'altra stampa), **mai per scegliere**: altrimenti si cancellerebbero proprio le
   differenze tra Vinted e CardTrader che vogliamo vedere.

Ciò che non si risolve resta senza carta, con il motivo: nell'app si mostra a parte.
"""

import re
from dataclasses import dataclass, field

from app.domain.regole import normalizza_testo

# Esiti dell'abbinamento, salvati in Annuncio.abbinamento
UNICA = "unica"  # il codice ha una sola stampa nel database
INDIZI = "indizi"  # gli indizi del titolo lasciano una sola stampa
PRESUNTA = "presunta"  # nessun indizio: si assume la stampa base del set del codice
AMBIGUO = "ambiguo"  # restano più stampe, o nessuna che corrisponda agli indizi
PREZZO_ANOMALO = "prezzo_anomalo"  # una stampa sola, ma il prezzo non è plausibile
SENZA_CARTA = "senza_carta"  # il codice non è nel database

# Esiti che danno una carta all'annuncio: entrano nella scheda della stampa e nei prezzi
ESITI_ABBINATI = (UNICA, INDIZI, PRESUNTA)

# ---- Tratti delle stampe (dai dati di CardTrader) ----

ALT = "alt"
MANGA = "manga"
WANTED = "wanted"
SP = "sp"
BOX_TOPPER = "box_topper"
FULL_ART = "full_art"
PRE_ERRATA = "pre_errata"
PROMO = "promo"
FOR_ASIA = "for_asia"
ANNIVERSARIO = "anniversario"
DEMO = "demo"
FOIL_SPECIALE = "foil_speciale"
TREASURE = "treasure"
NUMERATA = "numerata"
PRE_RELEASE = "pre_release"
ALTRO_SET = "altro_set"  # stampata in un set diverso da quello del codice (ristampa, promo...)

_BOOSTER = re.compile(r"^(op|eb)\d+$")


def normalizza_set(codice_set: str) -> str:
    """'EB-02' -> 'eb02', 'st-29' -> 'st29': come i set compaiono nei codici carta."""
    return re.sub(r"[^a-z0-9]", "", codice_set.lower())


def set_del_codice(codice: str) -> str:
    """OP01-051 -> 'op01': il set in cui la carta è uscita la prima volta."""
    return normalizza_set(codice.split("-")[0])


@dataclass(frozen=True)
class Stampa:
    """Una stampa candidata, con i prezzi di riferimento CardTrader (mediana NM per lingua)."""

    id: int
    codice: str
    set_codice: str
    versione: str | None = None
    rarita: str | None = None
    prezzi: dict[str, float] = field(default_factory=dict)
    set_nome: str = ""  # per riconoscere il set citato per nome ("Pillars of Strength")

    @property
    def set_norm(self) -> str:
        return normalizza_set(self.set_codice)

    def tratti(self) -> frozenset[str]:
        v = (self.versione or "").lower()
        rarita = (self.rarita or "").lower()
        origine = set_del_codice(self.codice)
        t: set[str] = set()
        if "alternate art" in v or rarita == "alternate art" or "parallel" in v:
            t.add(ALT)
        if "manga" in v:
            t.add(MANGA)
        if "wanted" in v:
            t.add(WANTED)
        # Le "SP" sono ristampe con illustrazione nuova in un booster successivo (OP01-047 in
        # OP04). CardTrader le chiama "Special Rare" o "Alternate Art"; le PRB sono altra cosa.
        if (
            "special rare" in rarita
            or "special rare" in v
            or "wanted" in v
            or (ALT in t and _BOOSTER.match(self.set_norm) and self.set_norm != origine)
        ):
            t.update({SP, ALT})
        if "box topper" in v:
            t.add(BOX_TOPPER)
        if "full art" in v or "full-art" in v:
            t.add(FULL_ART)
        if "pre-errata" in v or self.set_norm == "perrata":
            t.add(PRE_ERRATA)
        if rarita == "promo":
            t.add(PROMO)
        if "for asia" in v:
            t.add(FOR_ASIA)
        if "anniversary" in v:
            t.add(ANNIVERSARIO)
        if "demo" in v or self.set_norm == "demoone":
            t.add(DEMO)
        if any(p in v for p in ("jolly roger", "pirate foil", "textured", "gold")):
            t.add(FOIL_SPECIALE)
        if "treasure" in v or self.set_norm == "tcup":
            t.add(TREASURE)
        if "serial" in v:
            t.add(NUMERATA)
        if "pre-release" in v:
            t.add(PRE_RELEASE)
        if self.set_norm != origine:
            t.add(ALTRO_SET)
        return frozenset(t)


# ---- Indizi del titolo ----

# (tratto richiesto, espressione sul titolo normalizzato). "V2" è come Cardmarket chiama la
# seconda versione, quasi sempre l'Alternate Art.
_INDIZI: list[tuple[str, re.Pattern[str]]] = [
    (ALT, re.compile(r"\b(alt|alternat[a-z]*|aa|parallel[a-z]*|v ?2|variant[a-z]*)\b")),
    (MANGA, re.compile(r"\bmanga\b")),
    (WANTED, re.compile(r"\bwanted\b")),
    (SP, re.compile(r"\b(sp|spr|special)\b")),
    (BOX_TOPPER, re.compile(r"\bbox ?topper\b")),
    (FULL_ART, re.compile(r"\bfull ?art\b")),
    (PRE_ERRATA, re.compile(r"\bpre ?errata\b")),
    (PROMO, re.compile(r"\b(promo|not for sale|non in vendita)\b")),
    (FOR_ASIA, re.compile(r"\bfor asia\b")),
    (DEMO, re.compile(r"\bdemo\b")),
    (FOIL_SPECIALE, re.compile(r"\b(jolly roger|pirate foil|textured)\b")),
    (TREASURE, re.compile(r"\btreasure\b")),
    (NUMERATA, re.compile(r"\b(serial[a-z]*|numerat[ao])\b")),
    (PRE_RELEASE, re.compile(r"\bpre ?release\b")),
    (ALTRO_SET, re.compile(r"\b(reprint|ristampa|reimpression)\b")),
]
_ANNIVERSARIO = re.compile(r"\b(anniversary|anniversario|anniversaire|aniversario)\b")
# EB-02 "Anime 25th Collection": i venditori scrivono "25th collection", "25e anniversaire"...
_COLLEZIONE_25 = re.compile(
    r"\b25 ?(th|e|eme|esimo)?( anime)? (collection|collezione|anniv[a-z]*)\b"
)
# Codici di set citati da soli (non seguiti da un numero di carta): "prb01", "OP 05"
_SET_CITATO = re.compile(
    r"\b(op|eb|prb|st)[\s\-–]?(\d{1,2})\b(?![\s\-–]{1,3}\d{2,3}(?!\d))", re.IGNORECASE
)

# Tratti che un indizio rende accettabili anche se il titolo non li dice
# (chi scrive "wanted" non scrive anche "alt art" e "OP03")
_IMPLICA: dict[str, frozenset[str]] = {
    MANGA: frozenset({ALT}),
    WANTED: frozenset({ALT, SP, ALTRO_SET}),
    SP: frozenset({ALT, ALTRO_SET}),
    BOX_TOPPER: frozenset({ALT}),
    FULL_ART: frozenset({ALTRO_SET}),
    PRE_ERRATA: frozenset({ALTRO_SET}),
    PROMO: frozenset({ALTRO_SET}),
    FOR_ASIA: frozenset({PROMO, ALTRO_SET}),
    ANNIVERSARIO: frozenset({PROMO, ALTRO_SET}),
    DEMO: frozenset({PROMO, ALTRO_SET}),
    FOIL_SPECIALE: frozenset({ALTRO_SET}),
    TREASURE: frozenset({PROMO, SP, ALTRO_SET}),
    NUMERATA: frozenset({PROMO, ALTRO_SET}),
}

# Se nessuna stampa ha il tratto, l'indizio si legge così: CardTrader chiama "Alternate Art"
# alcune Box Topper di OP-01
_RIPIEGO: dict[str, str] = {BOX_TOPPER: ALT}


@dataclass(frozen=True)
class Indizi:
    tratti: frozenset[str] = frozenset()
    set_citati: frozenset[str] = frozenset()  # set diversi da quello del codice

    def __bool__(self) -> bool:
        return bool(self.tratti or self.set_citati)


def leggi_indizi(titolo: str, codice: str) -> Indizi:
    norm = normalizza_testo(titolo)
    tratti = {tratto for tratto, modello in _INDIZI if modello.search(norm)}
    origine = set_del_codice(codice)
    set_citati = {f"{p.lower()}{int(n):02d}" for p, n in _SET_CITATO.findall(titolo)}
    if _COLLEZIONE_25.search(norm):
        set_citati.add("eb02")
    elif _ANNIVERSARIO.search(norm):
        tratti.add(ANNIVERSARIO)
    set_citati.discard(origine)
    return Indizi(frozenset(tratti), frozenset(set_citati))


def _set_citati_per_nome(titolo: str, codice: str, stampe: list[Stampa]) -> set[str]:
    """Set citati per nome ("Pillars of Strength" = OP-03), tra quelli delle stampe candidate."""
    norm = f" {normalizza_testo(titolo)} "
    origine = set_del_codice(codice)
    citati = set()
    for s in stampe:
        nome = normalizza_testo(s.set_nome.split(":", 1)[-1])
        if len(nome) >= 8 and s.set_norm != origine and f" {nome} " in norm:
            citati.add(s.set_norm)
    return citati


# ---- Scelta ----


@dataclass(frozen=True)
class Scelta:
    esito: str
    stampa: Stampa | None = None
    candidate: int = 0  # stampe rimaste dopo gli indizi, per capire i casi ambigui

    @property
    def carta_id(self) -> int | None:
        return self.stampa.id if self.stampa and self.esito in ESITI_ABBINATI else None


def _compatibili(stampe: list[Stampa], richiesti: frozenset[str], set_citati) -> list[Stampa]:
    return [
        s
        for s in stampe
        if richiesti <= s.tratti() and (not set_citati or s.set_norm in set_citati)
    ]


def _senza_tratti_in_piu(stampe: list[Stampa], ammessi: frozenset[str]) -> list[Stampa]:
    return [s for s in stampe if s.tratti() <= ammessi]


def _togli_doppioni(stampe: list[Stampa]) -> list[Stampa]:
    """CardTrader a volte ha due righe per la stessa stampa (stesso set e versione)."""
    if len({(s.set_norm, (s.versione or "").strip().lower()) for s in stampe}) == 1:
        return [max(stampe, key=lambda s: (len(s.prezzi), -s.id))]
    return stampe


def prezzo_plausibile(prezzo: float, stampa: Stampa, lingua: str | None, esito: str) -> bool:
    """False se il prezzo è troppo lontano da CardTrader per essere questa stampa.

    Margini larghi: su Vinted i prezzi richiesti sono spesso alti, e per le carte da pochi
    centesimi conta la spedizione. Senza prezzi CardTrader non si può dire nulla.
    """
    riferimenti = (
        [stampa.prezzi[lingua]] if lingua in stampa.prezzi else list(stampa.prezzi.values())
    )
    if not riferimenti:
        return True
    # senza indizi si è più severi: è lì che si nascondono le Alternate Art non dichiarate
    volte, margine = (4, 5.0) if esito == PRESUNTA else (6, 10.0)
    massimo = max(riferimenti) * volte + margine
    minimo = min(riferimenti) / 5 - 1
    return minimo <= prezzo <= massimo


def scegli_stampa(
    titolo: str, codice: str, prezzo: float, lingua: str | None, stampe: list[Stampa]
) -> Scelta:
    """Sceglie la stampa dell'annuncio tra quelle con lo stesso codice, o dice perché non può."""
    if not stampe:
        return Scelta(SENZA_CARTA)

    indizi = leggi_indizi(titolo, codice)
    citati_per_nome = _set_citati_per_nome(titolo, codice, stampe)
    if citati_per_nome:
        indizi = Indizi(indizi.tratti, indizi.set_citati | citati_per_nome)
    if len(_togli_doppioni(stampe)) == 1:
        stampa, esito = _togli_doppioni(stampe)[0], UNICA
        candidate = 1
    else:
        richiesti = indizi.tratti
        compatibili = _compatibili(stampe, richiesti, indizi.set_citati)
        for tratto, sostituto in _RIPIEGO.items():
            if not compatibili and tratto in richiesti:
                richiesti = (richiesti - {tratto}) | {sostituto}
                compatibili = _compatibili(stampe, richiesti, indizi.set_citati)

        ammessi = set(richiesti)
        for tratto in richiesti:
            ammessi |= _IMPLICA.get(tratto, frozenset())
        if indizi.set_citati:
            ammessi.add(ALTRO_SET)
        rimaste = _senza_tratti_in_piu(compatibili, frozenset(ammessi))
        rimaste = _togli_doppioni(rimaste) if rimaste else rimaste
        if not rimaste and indizi.set_citati and compatibili:
            # il set citato basta se in quel set la carta ha una sola stampa
            rimaste = _togli_doppioni(compatibili)
        if len(rimaste) != 1:
            return Scelta(AMBIGUO, candidate=len(rimaste) or len(compatibili))
        stampa, esito, candidate = rimaste[0], INDIZI if indizi else PRESUNTA, 1

    if not prezzo_plausibile(prezzo, stampa, lingua, esito):
        return Scelta(PREZZO_ANOMALO, stampa, candidate)
    return Scelta(esito, stampa, candidate)
