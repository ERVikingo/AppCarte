"""Regole di dominio: lingue, condizioni, finiture, giochi e ID delle varianti.

I dati stanno nei file YAML della cartella `dati/`, pensati per essere modificati a mano.
Questo modulo li legge, li controlla e li espone al resto del backend.
"""

import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

CARTELLA_REGOLE = Path(__file__).parent / "dati"

STATO_TROVATO = "trovato"
STATO_AMBIGUO = "ambiguo"
STATO_ASSENTE = "assente"

CAMPI_ID_AMMESSI = {"gioco", "set", "numero", "rarita", "lingua", "finitura"}


class ErroreRegole(ValueError):
    """Le regole nei file YAML non sono valide. Il messaggio dice cosa correggere."""


class Lingua(BaseModel):
    codice: str
    etichetta: str
    nome: str
    attiva: bool = True
    alias: list[str] = Field(default_factory=list)


class Condizione(BaseModel):
    codice: str
    nome: str
    descrizione: str = ""
    ordine: int
    attiva: bool = True
    confluisce_in: str | None = None
    alias: list[str] = Field(default_factory=list)


class Ambiguo(BaseModel):
    termine: str
    candidati: list[str]


class Finitura(BaseModel):
    codice: str
    nome: str
    giochi: list[str] | None = None
    alias: list[str] = Field(default_factory=list)


class Gioco(BaseModel):
    codice: str
    nome: str
    attivo: bool = True
    alias: list[str] = Field(default_factory=list)
    finiture: list[str] = Field(default_factory=list)
    # Lingue in cui il gioco esiste; vuoto = nessun limite.
    lingue: list[str] = Field(default_factory=list)


@dataclass(frozen=True)
class Esito:
    """Risultato del riconoscimento di un testo.

    stato: "trovato", "ambiguo" (più possibilità, `codice` è quella scelta dalla regola
    `se_ambigua`) oppure "assente" (nessuna parola riconosciuta).
    """

    stato: str
    codice: str | None = None
    candidati: tuple[str, ...] = ()
    alias: str | None = None


def normalizza_testo(testo: str) -> str:
    """Minuscolo, senza accenti, solo lettere e numeri separati da uno spazio."""
    testo = unicodedata.normalize("NFKD", testo.lower())
    testo = "".join(c for c in testo if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", testo).strip()


class _Indice:
    """Elenco di alias normalizzati, cercati dal più lungo al più corto."""

    def __init__(self, voci: list[tuple[str, object]], etichetta: str):
        visti: dict[str, object] = {}
        for alias, payload in voci:
            chiave = normalizza_testo(alias)
            if not chiave:
                raise ErroreRegole(f"{etichetta}: alias vuoto per '{payload}'.")
            if chiave in visti and visti[chiave] != payload:
                raise ErroreRegole(
                    f"{etichetta}: l'alias '{alias}' è usato sia per '{visti[chiave]}' "
                    f"sia per '{payload}'. Un alias deve appartenere a una sola voce."
                )
            visti[chiave] = payload
        self._voci = sorted(visti.items(), key=lambda v: len(v[0]), reverse=True)

    def cerca(self, testo: str) -> tuple[str, object] | None:
        spazio = f" {normalizza_testo(testo)} "
        for chiave, payload in self._voci:
            if f" {chiave} " in spazio:
                return chiave, payload
        return None


def _codici_unici(voci, etichetta: str) -> None:
    visti: set[str] = set()
    for voce in voci:
        if voce.codice in visti:
            raise ErroreRegole(f"{etichetta}: il codice '{voce.codice}' è presente due volte.")
        visti.add(voce.codice)


class Regole:
    """Insieme delle regole già controllate e pronte all'uso."""

    def __init__(self, dati: dict[str, dict]):
        try:
            self._costruisci(dati)
        except ValidationError as errore:
            raise ErroreRegole(f"Campo mancante o non valido: {errore}") from errore
        except KeyError as errore:
            raise ErroreRegole(f"Nei file manca la sezione o il campo {errore}.") from errore
        except TypeError as errore:
            raise ErroreRegole(f"Struttura dei file non valida: {errore}") from errore

    def _costruisci(self, dati: dict[str, dict]) -> None:
        d_lingue = dati["lingue"]
        d_condizioni = dati["condizioni"]
        d_finiture = dati["finiture"]
        d_giochi = dati["giochi"]
        d_id = dati["identificativo"]

        self.lingue = [Lingua(**v) for v in d_lingue["lingue"]]
        self.condizioni = [Condizione(**v) for v in d_condizioni["condizioni"]]
        self.ambigui = [Ambiguo(**v) for v in d_condizioni.get("ambigui", [])]
        self.condizioni_fonti: dict[str, dict[str, str]] = d_condizioni.get("fonti") or {}
        self.finiture = [Finitura(**v) for v in d_finiture["finiture"]]
        self.giochi = [Gioco(**v) for v in d_giochi["giochi"]]

        self.lingue_se_assente = d_lingue.get("se_non_indicata", "sconosciuta")
        self.condizioni_se_assente = d_condizioni.get("se_non_indicata", "sconosciuta")
        self.condizioni_se_ambigua = d_condizioni.get("se_ambigua", "conservativa")
        self.finiture_se_assente = d_finiture.get("se_non_indicata", "sconosciuta")
        self.separatore_id = d_id.get("separatore", ":")
        self.campi_id = list(d_id["campi"])

        self._controlla()

        self._by_lingua = {v.codice: v for v in self.lingue}
        self._by_condizione = {v.codice: v for v in self.condizioni}
        self._by_finitura = {v.codice: v for v in self.finiture}
        self._by_gioco = {v.codice: v for v in self.giochi}

        self._idx_lingue = _Indice([(a, v.codice) for v in self.lingue for a in v.alias], "lingue")
        voci_cond: list[tuple[str, object]] = [
            (a, ("c", v.codice)) for v in self.condizioni for a in v.alias
        ]
        voci_cond += [(a.termine, ("a", a.termine)) for a in self.ambigui]
        self._idx_condizioni = _Indice(voci_cond, "condizioni")
        self._idx_giochi = _Indice([(a, v.codice) for v in self.giochi for a in v.alias], "giochi")
        self._idx_finiture: dict[str | None, _Indice] = {}
        self._cond_fonti = self._indicizza_fonti()

    def _indicizza_fonti(self) -> dict[str, dict[str, str]]:
        indice: dict[str, dict[str, str]] = {}
        for fonte, voci in self.condizioni_fonti.items():
            per_testo: dict[str, str] = {}
            for testo, codice in voci.items():
                chiave = normalizza_testo(str(testo))
                if chiave in per_testo and per_testo[chiave] != codice:
                    raise ErroreRegole(
                        f"condizioni (fonti/{fonte}): '{testo}' compare due volte "
                        "con codici diversi."
                    )
                per_testo[chiave] = codice
            indice[fonte] = per_testo
        return indice

    def _controlla(self) -> None:
        _codici_unici(self.lingue, "lingue")
        _codici_unici(self.condizioni, "condizioni")
        _codici_unici(self.finiture, "finiture")
        _codici_unici(self.giochi, "giochi")

        cond = {v.codice for v in self.condizioni}
        for v in self.condizioni:
            if v.confluisce_in is not None and v.confluisce_in not in cond:
                raise ErroreRegole(
                    f"condizioni: '{v.codice}' confluisce in '{v.confluisce_in}', che non esiste."
                )
            if v.confluisce_in == v.codice:
                raise ErroreRegole(f"condizioni: '{v.codice}' confluisce in se stessa.")
        for a in self.ambigui:
            if len(a.candidati) < 2:
                raise ErroreRegole(
                    f"condizioni: la frase ambigua '{a.termine}' deve avere almeno 2 candidati."
                )
            for c in a.candidati:
                if c not in cond:
                    raise ErroreRegole(
                        f"condizioni: la frase ambigua '{a.termine}' cita '{c}', che non esiste."
                    )
        if len({v.ordine for v in self.condizioni}) != len(self.condizioni):
            raise ErroreRegole("condizioni: due condizioni hanno lo stesso 'ordine'.")
        if not isinstance(self.condizioni_fonti, dict) or not all(
            isinstance(voci, dict) for voci in self.condizioni_fonti.values()
        ):
            raise ErroreRegole("condizioni: 'fonti' deve elencare, per ogni fonte, testo: codice.")
        for fonte, voci in self.condizioni_fonti.items():
            for testo, codice in voci.items():
                if codice not in cond:
                    raise ErroreRegole(
                        f"condizioni (fonti/{fonte}): '{testo}' punta a '{codice}', che non esiste."
                    )

        gioco_codici = {v.codice for v in self.giochi}
        fin_codici = {v.codice for v in self.finiture}
        for f in self.finiture:
            for g in f.giochi or []:
                if g not in gioco_codici:
                    raise ErroreRegole(
                        f"finiture: '{f.codice}' cita il gioco '{g}', che non esiste."
                    )
        for g in self.giochi:
            for f in g.finiture:
                if f not in fin_codici:
                    raise ErroreRegole(
                        f"giochi: '{g.codice}' cita la finitura '{f}', che non esiste."
                    )
        lingua_codici = {v.codice for v in self.lingue}
        for g in self.giochi:
            for lingua in g.lingue:
                if lingua not in lingua_codici:
                    raise ErroreRegole(
                        f"giochi: '{g.codice}' cita la lingua '{lingua}', che non esiste."
                    )

        for nome, valore, ammessi in [
            ("lingue", self.lingue_se_assente, {"sconosciuta", "scarta"}),
            ("condizioni", self.condizioni_se_assente, {"sconosciuta", "scarta"}),
            ("condizioni (se_ambigua)", self.condizioni_se_ambigua, {"conservativa", "scarta"}),
            ("finiture", self.finiture_se_assente, {"sconosciuta", "normale", "scarta"}),
        ]:
            if valore not in ammessi:
                raise ErroreRegole(
                    f"{nome}: valore '{valore}' non valido. Valori ammessi: "
                    f"{', '.join(sorted(ammessi))}."
                )

        sconosciuti = [c for c in self.campi_id if c not in CAMPI_ID_AMMESSI]
        if sconosciuti:
            raise ErroreRegole(
                f"identificativo: campi non validi {sconosciuti}. "
                f"Ammessi: {', '.join(sorted(CAMPI_ID_AMMESSI))}."
            )
        if len(set(self.campi_id)) != len(self.campi_id):
            raise ErroreRegole("identificativo: un campo è ripetuto.")

    # ---- Riconoscimento dei testi degli annunci ----

    def riconosci_gioco(self, testo: str) -> Esito:
        trovato = self._idx_giochi.cerca(testo)
        if trovato is None:
            return Esito(STATO_ASSENTE)
        return Esito(STATO_TROVATO, codice=str(trovato[1]), alias=trovato[0])

    def riconosci_lingua(self, testo: str) -> Esito:
        trovato = self._idx_lingue.cerca(testo)
        if trovato is None:
            return Esito(STATO_ASSENTE)
        return Esito(STATO_TROVATO, codice=str(trovato[1]), alias=trovato[0])

    def riconosci_condizione(self, testo: str) -> Esito:
        trovato = self._idx_condizioni.cerca(testo)
        if trovato is None:
            return Esito(STATO_ASSENTE)
        alias, (tipo, valore) = trovato
        if tipo == "c":
            return Esito(STATO_TROVATO, codice=self._risolvi_condizione(valore), alias=alias)
        voce = next(a for a in self.ambigui if a.termine == valore)
        peggiore = max(voce.candidati, key=lambda c: self._by_condizione[c].ordine)
        scelta = None if self.condizioni_se_ambigua == "scarta" else peggiore
        if scelta is not None:
            scelta = self._risolvi_condizione(scelta)
        return Esito(
            STATO_AMBIGUO,
            codice=scelta,
            candidati=tuple(self._risolvi_condizione(c) for c in voce.candidati),
            alias=alias,
        )

    def condizione_da_fonte(self, fonte: str, testo: str) -> Esito:
        """La nostra condizione per il testo usato da una fonte di dati (es. "cardtrader").

        Il confronto è esatto e vale solo per quella fonte (vedi `fonti` in condizioni.yaml).
        Una condizione che confluisce in un'altra viene già risolta (Mint -> NM).
        """
        codice = self._cond_fonti.get(fonte, {}).get(normalizza_testo(testo or ""))
        if codice is None:
            return Esito(STATO_ASSENTE, alias=testo or None)
        return Esito(STATO_TROVATO, codice=self._risolvi_condizione(codice), alias=testo)

    def riconosci_finitura(self, testo: str, gioco: str | None = None) -> Esito:
        if gioco not in self._idx_finiture:
            ammesse = self._finiture_di(gioco)
            self._idx_finiture[gioco] = _Indice(
                [(a, v.codice) for v in ammesse for a in v.alias], "finiture"
            )
        trovato = self._idx_finiture[gioco].cerca(testo)
        if trovato is None:
            return Esito(STATO_ASSENTE)
        return Esito(STATO_TROVATO, codice=str(trovato[1]), alias=trovato[0])

    def _finiture_di(self, gioco: str | None) -> list[Finitura]:
        if gioco is None:
            return self.finiture
        if gioco not in self._by_gioco:
            raise ErroreRegole(f"Gioco '{gioco}' non esiste.")
        ammesse = set(self._by_gioco[gioco].finiture)
        return [f for f in self.finiture if f.codice in ammesse]

    def _risolvi_condizione(self, codice: str) -> str:
        visti = set()
        while self._by_condizione[codice].confluisce_in is not None:
            if codice in visti:
                raise ErroreRegole(
                    f"condizioni: 'confluisce_in' forma un giro che include '{codice}'."
                )
            visti.add(codice)
            codice = self._by_condizione[codice].confluisce_in
        return codice

    # ---- Stato delle voci ----

    def lingua_attiva(self, codice: str) -> bool:
        return self._by_lingua[codice].attiva

    def condizione_attiva(self, codice: str) -> bool:
        return self._by_condizione[self._risolvi_condizione(codice)].attiva

    def gioco_attivo(self, codice: str) -> bool:
        return self._by_gioco[codice].attivo

    def lingue_del_gioco(self, gioco: str) -> list[str]:
        """Codici delle lingue in cui il gioco esiste (tutte le lingue attive se non è indicato)."""
        voce = self._by_gioco.get(gioco)
        if voce is not None and voce.lingue:
            return list(voce.lingue)
        return [v.codice for v in self.lingue if v.attiva]

    def lingua_del_gioco(self, gioco: str, lingua: str) -> bool:
        """True se il gioco esiste in quella lingua (o se il gioco non ha un elenco di lingue)."""
        voce = self._by_gioco.get(gioco)
        return voce is None or not voce.lingue or lingua in voce.lingue

    # ---- ID delle varianti ----

    def costruisci_id_variante(self, **campi: str) -> str:
        """Compone l'ID di una carta dai campi indicati nelle regole (gioco, set, numero...)."""
        mancanti = [c for c in self.campi_id if not str(campi.get(c, "")).strip()]
        if mancanti:
            raise ErroreRegole(f"ID variante: mancano i campi {mancanti}.")
        extra = [c for c in campi if c not in self.campi_id]
        if extra:
            raise ErroreRegole(
                f"ID variante: i campi {extra} non sono previsti da identificativo.yaml."
            )
        gioco = campi.get("gioco")
        lingua = campi.get("lingua")
        finitura = campi.get("finitura")
        if gioco is not None and gioco not in self._by_gioco:
            raise ErroreRegole(f"ID variante: gioco '{gioco}' non esiste.")
        if lingua is not None and lingua not in self._by_lingua:
            raise ErroreRegole(f"ID variante: lingua '{lingua}' non esiste.")
        if finitura is not None:
            if finitura not in self._by_finitura:
                raise ErroreRegole(f"ID variante: finitura '{finitura}' non esiste.")
            if gioco is not None and finitura not in self._by_gioco[gioco].finiture:
                raise ErroreRegole(
                    f"ID variante: la finitura '{finitura}' non esiste per il gioco '{gioco}'."
                )
        parti = [str(campi[c]).strip().lower() for c in self.campi_id]
        return self.separatore_id.join(parti)


def costruisci_regole(dati: dict[str, dict]) -> Regole:
    """Crea le regole da dizionari già caricati (utile nei test)."""
    return Regole(dati)


def _leggi(cartella: Path, nome: str) -> dict:
    percorso = cartella / f"{nome}.yaml"
    try:
        with percorso.open(encoding="utf-8") as file:
            contenuto = yaml.safe_load(file)
    except FileNotFoundError as errore:
        raise ErroreRegole(f"File mancante: {percorso}") from errore
    except yaml.YAMLError as errore:
        raise ErroreRegole(f"{percorso.name}: errore di sintassi YAML. {errore}") from errore
    if not isinstance(contenuto, dict):
        raise ErroreRegole(f"{percorso.name}: il file è vuoto o non è nel formato atteso.")
    return contenuto


def carica_regole_da(cartella: Path = CARTELLA_REGOLE) -> Regole:
    """Legge e controlla i file YAML della cartella indicata."""
    dati = {
        nome: _leggi(cartella, nome)
        for nome in ("lingue", "condizioni", "finiture", "giochi", "identificativo")
    }
    return Regole(dati)


@lru_cache(maxsize=1)
def regole() -> Regole:
    """Regole del progetto, lette una sola volta."""
    return carica_regole_da()


def ricarica_regole() -> Regole:
    """Rilegge i file YAML (dopo averli modificati)."""
    regole.cache_clear()
    return regole()
