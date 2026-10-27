"""Il titolo di un annuncio nomina la carta giusta? Serve a ordinare gli annunci, non a scartarli.

Non si scarta nulla per il nome: molte carte sono eventi o luoghi ("Finger Pistol") e il
venditore scrive il personaggio disegnato ("Rob Lucci"), oppure usa un altro nome ("Kizaru"
per Borsalino, "Rufy" per Luffy). Su 5.000 annunci abbinati solo 49 nominavano un altro
personaggio, e circa metà erano comunque giusti. Il nome serve quindi a mettere in cima gli
annunci più sicuri e a segnalare quelli dubbi.
"""

from collections import Counter
from collections.abc import Iterable

from app.domain.regole import normalizza_testo

GIUSTO = "giusto"  # il titolo contiene il nome della carta
ALTRO = "altro"  # il titolo nomina un altro personaggio e non questa carta

# Come i venditori italiani, francesi e spagnoli chiamano alcuni personaggi
_ALIAS: dict[str, set[str]] = {
    "luffy": {"rufy"},
    "newgate": {"barbabianca", "whitebeard", "barbablanca"},
    "teach": {"barbanera", "blackbeard", "barbanegra"},
    "borsalino": {"kizaru"},
    "sakazuki": {"akainu"},
    "kuzan": {"aokiji"},
    "issho": {"fujitora"},
    "enel": {"ener"},
    "usopp": {"usop"},
    "kaido": {"kaidou"},
    "linlin": {"bigmom"},
    "donquixote": {"quijote", "quixote"},
}

# Parole che compaiono nei nomi delle carte ma anche nei titoli per tutt'altro motivo
_GENERICHE = set(
    "the and for card carta carte cartes karte game piece one alt art rare super secret leader "
    "foil jap japan japanese english eng promo parallel version mint near gold silver special "
    "best collection pack box set king queen jack dawn treasure gear stars force water kami "
    "varie little claw new era sea world".split()
)


# Cognomi condivisi da più personaggi: da soli non dicono quale carta è
_FAMIGLIE = set(
    "monkey charlotte vinsmoke donquixote portgas kozuki kouzuki nefeltari marshall edward "
    "gol boa".split()
)


def _parole(nome: str) -> set[str]:
    return {p for p in normalizza_testo(nome).split() if len(p) >= 3}


class IndiceNomi:
    """I nomi di tutte le carte, per riconoscere quando un titolo parla di un altro personaggio."""

    def __init__(self, nomi: Iterable[str]):
        self._frequenza: Counter[str] = Counter()
        for nome in set(nomi):
            self._frequenza.update(_parole(nome))
        # parole "distintive": compaiono in pochi nomi (non "monkey", "charlotte", "vinsmoke")
        self._di_personaggi = {
            p for p, n in self._frequenza.items() if len(p) >= 4 and n < 3 and p not in _GENERICHE
        }

    def proprie(self, nome: str) -> set[str]:
        """Le parole del nome che bastano a riconoscerlo, con gli alias ("rufy" per Luffy)."""
        parole = _parole(nome)
        # senza i cognomi di famiglia: "monkey" non basta a dire Luffy (c'è anche Garp, Dragon...)
        proprie = (parole - _FAMIGLIE) or set(parole)
        for parola in parole:
            proprie |= _ALIAS.get(parola, set())
        return proprie

    def nome_nel_titolo(self, titolo: str, nome: str) -> str | None:
        """GIUSTO, ALTRO oppure None se il titolo non nomina nessuno (solo il codice)."""
        nel_titolo = set(normalizza_testo(titolo).split())
        proprie = self.proprie(nome)
        if nel_titolo & proprie:
            return GIUSTO
        if nel_titolo & (self._di_personaggi - proprie):
            return ALTRO
        return None
