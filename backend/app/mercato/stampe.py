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
import statistics
from collections import Counter
from dataclasses import dataclass, field

from app.domain.regole import normalizza_testo

# Esiti dell'abbinamento, salvati in Annuncio.abbinamento
UNICA = "unica"  # il codice ha una sola stampa nel database
INDIZI = "indizi"  # gli indizi del titolo lasciano una sola stampa
PRESUNTA = "presunta"  # nessun indizio: si assume la stampa base del set del codice
# nessun indizio e prezzo da base impossibile: una sola altra stampa del set ha un prezzo
# compatibile (Alternate Art non dichiarata). È l'unico caso in cui il prezzo aiuta a scegliere
DEDOTTA = "dedotta"
AMBIGUO = "ambiguo"  # restano più stampe, o nessuna che corrisponda agli indizi
PREZZO_ANOMALO = "prezzo_anomalo"  # una stampa sola, ma il prezzo non è plausibile
SENZA_CARTA = "senza_carta"  # il codice non è nel database
# abbinato, ma il prezzo è lontanissimo da quello degli altri annunci della stessa stampa:
# quasi sempre è un'altra stampa (si decide dopo, guardando il gruppo: vedi vinted.py)
FUORI_GRUPPO = "fuori_gruppo"
# abbinato senza indizi (presunta o dedotta) ma il titolo nomina un altro personaggio
NOME_DIVERSO = "nome_diverso"

# Esiti incerti: lo stesso codice, stampa non determinata. Si mostrano a parte, mai nei prezzi
ESITI_INCERTI = (AMBIGUO, PREZZO_ANOMALO, FUORI_GRUPPO, NOME_DIVERSO)

# Esiti che danno una carta all'annuncio: entrano nella scheda della stampa e nei prezzi
ESITI_ABBINATI = (UNICA, INDIZI, PRESUNTA, DEDOTTA)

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


def set_di_origine(codice: str, stampe: list["Stampa"]) -> str:
    """Il set della stampa base. Di solito è quello del codice, ma non sempre: CardTrader mette
    le EB04 nei set OP14 e OP15, e le promo P-001 non hanno un set nel codice."""
    dal_codice = set_del_codice(codice)
    if not stampe or any(s.set_norm == dal_codice for s in stampe):
        return dal_codice
    base = [
        s
        for s in stampe
        if not (s.versione or "").strip()
        and (s.rarita or "").lower() not in ("alternate art", "special rare")
    ]
    non_promo = [s for s in base if (s.rarita or "").lower() != "promo"]
    conteggi = Counter(s.set_norm for s in (non_promo or base or stampe))
    return min(conteggi, key=lambda k: (-conteggi[k], not _BOOSTER.match(k), k))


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
    nome: str = ""  # nome della carta ("Usopp"), per controllare il titolo

    @property
    def set_norm(self) -> str:
        return normalizza_set(self.set_codice)

    def tratti(self, origine: str | None = None) -> frozenset[str]:
        v = (self.versione or "").lower()
        rarita = (self.rarita or "").lower()
        origine = origine or set_del_codice(self.codice)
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
    (TREASURE, re.compile(r"\b(treasure|tr)\b")),
    (NUMERATA, re.compile(r"\b(serial[a-z]*|numerat[ao])\b")),
    (PRE_RELEASE, re.compile(r"\bpre ?release\b")),
    (ALTRO_SET, re.compile(r"\b(reprint|ristampa|reimpression)\b")),
]
_ANNIVERSARIO = re.compile(r"\b(anniversary|anniversario|anniversaire|aniversario)\b")
# EB-02 "Anime 25th Collection": i venditori scrivono "25th collection", "25e anniversaire"...
_COLLEZIONE_25 = re.compile(
    r"\b25 ?(th|e|eme|esimo)?( anime)? (collection|collezione|anniv[a-z]*)\b"
)
# "V.1" è la prima versione di Cardmarket: la stampa base, detta esplicitamente
_PRIMA_VERSIONE = re.compile(r"\bv ?1\b")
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
    base: bool = False  # il titolo dice che è la prima versione ("V.1")

    def __bool__(self) -> bool:
        return bool(self.tratti or self.set_citati or self.base)


def leggi_indizi(titolo: str, codice: str, origine: str | None = None) -> Indizi:
    norm = normalizza_testo(titolo)
    tratti = {tratto for tratto, modello in _INDIZI if modello.search(norm)}
    origine = origine or set_del_codice(codice)
    set_citati = {f"{p.lower()}{int(n):02d}" for p, n in _SET_CITATO.findall(titolo)}
    if _COLLEZIONE_25.search(norm):
        set_citati.add("eb02")
    elif _ANNIVERSARIO.search(norm):
        tratti.add(ANNIVERSARIO)
    set_citati.discard(origine)
    base = bool(_PRIMA_VERSIONE.search(norm)) and not tratti
    return Indizi(frozenset(tratti), frozenset(set_citati), base)


def _set_citati_per_nome(titolo: str, origine: str, stampe: list[Stampa]) -> set[str]:
    """Set citati per nome ("Pillars of Strength" = OP-03), tra quelli delle stampe candidate."""
    norm = f" {normalizza_testo(titolo)} "
    citati = set()
    for s in stampe:
        nome = normalizza_testo(s.set_nome.split(":", 1)[-1])
        if len(nome) >= 8 and f" {nome} " in norm:
            citati.add(s.set_norm)
    return citati  # può contenere anche il set di origine: chi lo usa decide


_SET_STAMPA = re.compile(r"^(op|eb|prb|st)\d+$|^(perrata|rpack)$")


def _versioni_promo(stampe: list[Stampa], origine: str) -> set[tuple[str, str]]:
    """Le versioni promozionali della carta: promo, premium collection, playmat, eventi...

    Si contano le versioni diverse (set e versione), non le righe di CardTrader.
    """
    return {
        (s.set_norm, (s.versione or "").strip().lower())
        for s in stampe
        if PROMO in s.tratti(origine)
        or (ALTRO_SET in s.tratti(origine) and not _SET_STAMPA.match(s.set_norm))
    }


def _gemelle_in_ristampa(scelta: Stampa, compatibili: list[Stampa], origine: str) -> list[Stampa]:
    """Stampe uguali a quella scelta ma in una ristampa, con un'illustrazione propria.

    Esempio: OP04-112 Alternate Art esiste in OP-04 e in PRB-01 con due disegni diversi e prezzi
    vicini. Se il titolo dice solo "alt art", scegliere OP-04 per abitudine è un'ipotesi, non un
    indizio: meglio lasciare l'annuncio incerto. Per la stampa base il problema non c'è (la
    ristampa ha lo stesso disegno e costa uguale).
    """
    tratti = scelta.tratti(origine)
    if ALT not in tratti or ALTRO_SET in tratti:
        return []
    return [
        s
        for s in compatibili
        if s.id != scelta.id
        and s.tratti(origine) == tratti | {ALTRO_SET}
        and s.prezzi
        and PROMO not in s.tratti(origine)
    ]


# Parole troppo comuni per riconoscere una versione dal suo nome
_GENERICHE = set(
    "promo card cards foil non rare art alternate special secret super common uncommon leader "
    "reprint fixed full version stamp set pack edition limited exclusive japanese english "
    "chinese french korean asia asian wanted manga panel box topper treasure gold silver "
    "parallel the of and".split()
)
_FINALI = ("promo", "exclusive", "stamp", "card", "set")


def _compatta(testo: str) -> str:
    """Testo normalizzato con lettere e numeri attaccati: "Round 1" e "ROUND1" -> "round1"."""
    return re.sub(r"(?<=[a-z]) (?=\d)", "", normalizza_testo(testo))


def _nomi_versione(stampa: Stampa) -> list[str]:
    """I pezzi della versione CardTrader abbastanza particolari da cercarli nel titolo."""
    nomi = []
    for pezzo in (stampa.versione or "").split("|"):
        parole = _compatta(pezzo).split()
        while parole and parole[-1] in _FINALI:
            parole.pop()
        if parole[:2] == ["one", "piece"]:
            parole = parole[2:]  # "One Piece Base Shop": i venditori scrivono "Base Shop"
        nome = " ".join(parole)
        if len(nome) >= 6 and any(len(p) >= 4 and p not in _GENERICHE for p in parole):
            nomi.append(nome)
    return nomi


def _nominate(titolo: str, stampe: list[Stampa]) -> list[Stampa]:
    """Stampe la cui versione è scritta nel titolo ("Ichiban Kuji", "Round 1", "Silver")."""
    norm = f" {_compatta(titolo)} "
    return [s for s in stampe if any(f" {n} " in norm for n in _nomi_versione(s))]


# ---- Scelta ----


@dataclass(frozen=True)
class Scelta:
    esito: str
    stampa: Stampa | None = None
    candidate: int = 0  # stampe rimaste dopo gli indizi, per capire i casi ambigui

    @property
    def carta_id(self) -> int | None:
        return self.stampa.id if self.stampa and self.esito in ESITI_ABBINATI else None


def _compatibili(
    stampe: list[Stampa], richiesti: frozenset[str], set_citati, origine: str
) -> list[Stampa]:
    return [
        s
        for s in stampe
        if richiesti <= s.tratti(origine) and (not set_citati or s.set_norm in set_citati)
    ]


def _senza_tratti_in_piu(
    stampe: list[Stampa], ammessi: frozenset[str], origine: str
) -> list[Stampa]:
    return [s for s in stampe if s.tratti(origine) <= ammessi]


def _togli_doppioni(stampe: list[Stampa]) -> list[Stampa]:
    """CardTrader a volte ha due righe per la stessa stampa (stesso set e versione)."""
    if len({(s.set_norm, (s.versione or "").strip().lower()) for s in stampe}) == 1:
        return [max(stampe, key=lambda s: (len(s.prezzi), -s.id))]
    return stampe


def _riferimenti(stampa: Stampa, lingua: str | None) -> list[float]:
    if lingua in stampa.prezzi:
        return [stampa.prezzi[lingua]]
    return list(stampa.prezzi.values())


def _prezzo_vicino(
    prezzo: float, stampa: Stampa, lingua: str | None, solo_lingua: bool = False
) -> bool:
    """Margine stretto (un terzo, tre volte), usato solo per dedurre la stampa.

    Con `solo_lingua`, se la lingua dell'annuncio è nota e la stampa non ha un prezzo in quella
    lingua, la stampa non è vicina: i prezzi delle altre lingue non dicono nulla sul prezzo in
    quella."""
    if solo_lingua and lingua and stampa.prezzi and lingua not in stampa.prezzi:
        return False
    riferimenti = _riferimenti(stampa, lingua)
    return bool(riferimenti) and min(riferimenti) / 3 <= prezzo <= max(riferimenti) * 3


def _dedurre(
    prezzo: float, lingua: str | None, base: Stampa, stampe: list[Stampa], origine: str
) -> Stampa | None:
    """L'unica altra stampa compatibile con il prezzo, se è del set di origine e non è promo.

    Prudente: se anche una ristampa o una promo ha un prezzo compatibile non si deduce nulla,
    e nemmeno se una stampa non promo è senza prezzi (potrebbe essere lei).
    """
    altre = [s for s in stampe if s.id != base.id]
    if any(not s.prezzi and PROMO not in s.tratti(origine) for s in altre):
        return None
    # Una promo o una stampa di un altro set blocca la deduzione solo se ha un prezzo nella
    # lingua dell'annuncio: la 3rd Anniversary con i soli prezzi EN e ZH non è un'alternativa a
    # un'Alternate Art giapponese. Per le stampe del set di origine il confronto resta largo
    # (per esempio un annuncio francese che si confronta con i prezzi delle altre lingue)
    vicine = _togli_doppioni(
        [
            s
            for s in altre
            if _prezzo_vicino(
                prezzo, s, lingua, solo_lingua=bool(s.tratti(origine) & {ALTRO_SET, PROMO})
            )
        ]
    )
    if len(vicine) != 1 or vicine[0].tratti(origine) & {ALTRO_SET, PROMO}:
        return None
    return vicine[0]


def prezzo_plausibile(prezzo: float, stampa: Stampa, lingua: str | None, esito: str) -> bool:
    """False se il prezzo è troppo lontano da CardTrader per essere questa stampa.

    Margini larghi: su Vinted i prezzi richiesti sono spesso alti, e per le carte da pochi
    centesimi conta la spedizione. Senza prezzi CardTrader non si può dire nulla.
    """
    riferimenti = _riferimenti(stampa, lingua)
    if not riferimenti:
        return True
    # senza indizi si è più severi: è lì che si nascondono le Alternate Art non dichiarate.
    # Anche nel riferimento: la mediana delle lingue, non la più cara (la cinese spesso è fuori
    # scala e farebbe passare per base un'Alternate Art a 15 €)
    if esito == PRESUNTA:
        volte, margine, riferimento = 4, 5.0, statistics.median(riferimenti)
    else:
        volte, margine, riferimento = 6, 10.0, max(riferimenti)
    massimo = riferimento * volte + margine
    minimo = min(riferimenti) / 5 - 1
    return minimo <= prezzo <= massimo


def scegli_stampa(
    titolo: str, codice: str, prezzo: float, lingua: str | None, stampe: list[Stampa]
) -> Scelta:
    """Sceglie la stampa dell'annuncio tra quelle con lo stesso codice, o dice perché non può."""
    if not stampe:
        return Scelta(SENZA_CARTA)

    origine = set_di_origine(codice, stampe)
    indizi = leggi_indizi(titolo, codice, origine)
    citati_per_nome = _set_citati_per_nome(titolo, origine, stampe)
    origine_citata = origine in citati_per_nome  # "Kingdoms of Intrigue" per OP04-112
    citati_per_nome.discard(origine)
    if citati_per_nome:
        indizi = Indizi(indizi.tratti, indizi.set_citati | citati_per_nome, indizi.base)
    nominate = _togli_doppioni(_nominate(titolo, stampe)) if len(stampe) > 1 else []
    if len(_togli_doppioni(stampe)) == 1:
        stampa, esito = _togli_doppioni(stampe)[0], UNICA
        candidate = 1
    elif len(nominate) == 1:
        # il titolo scrive il nome della versione: vale più delle parole generiche
        stampa, esito, candidate = nominate[0], INDIZI, 1
    else:
        richiesti = indizi.tratti
        compatibili = _compatibili(stampe, richiesti, indizi.set_citati, origine)
        for tratto, sostituto in _RIPIEGO.items():
            if not compatibili and tratto in richiesti:
                richiesti = (richiesti - {tratto}) | {sostituto}
                compatibili = _compatibili(stampe, richiesti, indizi.set_citati, origine)

        ammessi = set(richiesti)
        for tratto in richiesti:
            ammessi |= _IMPLICA.get(tratto, frozenset())
        if indizi.set_citati:
            ammessi.add(ALTRO_SET)
        rimaste = _senza_tratti_in_piu(compatibili, frozenset(ammessi), origine)
        rimaste = _togli_doppioni(rimaste) if rimaste else rimaste
        if not rimaste and (indizi.set_citati or richiesti) and compatibili:
            # il titolo indica un set o una versione e una sola stampa ce l'ha: è lei, anche
            # se ha altri tratti ("alt" quando l'unica illustrazione diversa è la SP)
            rimaste = _togli_doppioni(compatibili)
        if len(rimaste) != 1:
            return Scelta(AMBIGUO, candidate=len(rimaste) or len(compatibili))
        gemelle = [] if indizi.set_citati or origine_citata else rimaste
        if gemelle and _gemelle_in_ristampa(rimaste[0], compatibili, origine):
            return Scelta(AMBIGUO, candidate=2)
        if richiesti == {PROMO} and not indizi.set_citati:
            # "promo" da solo non dice quale: OP10-042 ha Base Shop, Playmat, Coliseum e
            # For Asia. Basta solo se la carta ha una promo sola
            diverse = _versioni_promo(stampe, origine)
            if len(diverse) >= 2:
                return Scelta(AMBIGUO, candidate=len(diverse))
        stampa, esito, candidate = rimaste[0], INDIZI if indizi else PRESUNTA, 1

    if not prezzo_plausibile(prezzo, stampa, lingua, esito):
        if esito == PRESUNTA:
            dedotta = _dedurre(prezzo, lingua, stampa, stampe, origine)
            if dedotta is not None:
                return Scelta(DEDOTTA, dedotta, candidate)
        return Scelta(PREZZO_ANOMALO, stampa, candidate)
    return Scelta(esito, stampa, candidate)
