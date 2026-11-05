"""Lettura e scrittura del CSV degli acquisti (senza database).

Il file ha una riga per acquisto. Il separatore in uscita è il punto e virgola con la virgola
decimale, così Excel in italiano lo apre in colonne; in entrata si accettano sia `;` sia `,`
(si capisce dalla riga di intestazione) e sia `10,50` sia `10.50`.

Colonne (le intestazioni sono in italiano, maiuscole e minuscole non contano):

- `carta_id`: identifica la stampa esatta; è quello che scrive l'esportazione. In alternativa
  `codice` (es. OP01-051), con `set` e `versione` per scegliere tra più stampe dello stesso codice.
- `lingua`, `quantita`, `costo_unitario`: obbligatorie.
- `societa_grading` e `voto` (es. PSA e 9,5): solo per le carte gradate, vanno insieme e
  senza `condizione`. I prodotti sigillati si indicano con il loro `carta_id`.
- `foil` (si): la versione foil di una carta che esiste anche normale.
- `condizione`, `spese`, `data_acquisto` (AAAA-MM-GG o GG/MM/AAAA), `ubicazione` (il nome),
  `note`: facoltative.

Le colonne in più (`nome`, `copie_vendute`...) si ignorano. Importare di nuovo un file
esportato aggiunge acquisti nuovi: non cerca doppioni.
"""

import csv
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

COLONNE_ESPORTAZIONE = [
    "carta_id",
    "codice",
    "nome",
    "set",
    "versione",
    "lingua",
    "condizione",
    "societa_grading",
    "voto",
    "foil",
    "quantita",
    "costo_unitario",
    "spese",
    "data_acquisto",
    "ubicazione",
    "note",
    "copie_vendute",
]

MAX_RIGHE = 5000
MAX_BYTE = 2_000_000

_INIZI_PERICOLOSI = ("=", "+", "-", "@", "\t", "\r")


class ErroreCsv(ValueError):
    """Il file non si può leggere affatto (non una riga sbagliata: tutto il file)."""


@dataclass
class RigaLetta:
    numero: int  # numero di riga nel file (l'intestazione è la 1)
    carta_id: int | None
    codice: str | None
    set: str | None
    versione: str | None
    lingua: str
    condizione: str | None
    societa_grading: str | None
    voto: Decimal | None
    quantita: int
    costo_unitario: Decimal
    spese: Decimal
    data_acquisto: date | None
    ubicazione: str | None
    note: str | None
    foil: bool = False


@dataclass
class ErroreRiga:
    riga: int
    messaggio: str


def _protetto(valore: str) -> str:
    """Il foglio di calcolo non deve eseguire come formula un testo scritto da un utente."""
    return "'" + valore if valore.startswith(_INIZI_PERICOLOSI) else valore


def _scoperto(testo: str | None) -> str | None:
    """Toglie l'apostrofo messo da `_protetto` quando si rilegge un file esportato."""
    if testo and testo.startswith("'") and testo[1:].startswith(_INIZI_PERICOLOSI):
        return testo[1:]
    return testo


def _formatta_numero(numero: Decimal) -> str:
    return f"{numero:.2f}".replace(".", ",")


def scrivi(righe: list[dict]) -> str:
    """Testo CSV con le colonne di COLONNE_ESPORTAZIONE; un dizionario per acquisto."""
    uscita = io.StringIO()
    scrittore = csv.writer(uscita, delimiter=";", lineterminator="\r\n")
    scrittore.writerow(COLONNE_ESPORTAZIONE)
    for riga in righe:
        celle = []
        for colonna in COLONNE_ESPORTAZIONE:
            valore = riga.get(colonna)
            if valore is None:
                celle.append("")
            elif isinstance(valore, Decimal):
                celle.append(_formatta_numero(valore))
            elif isinstance(valore, date):
                celle.append(valore.isoformat())
            else:
                celle.append(_protetto(str(valore)))
        scrittore.writerow(celle)
    return uscita.getvalue()


def decodifica(contenuto: bytes) -> str:
    if len(contenuto) > MAX_BYTE:
        raise ErroreCsv("Il file è troppo grande (massimo 2 MB).")
    try:
        return contenuto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenuto.decode("cp1252", errors="replace")  # file salvato da Excel


def _numero(testo: str) -> Decimal:
    pulito = testo.strip().replace("€", "").replace(" ", "")
    if "," in pulito and "." in pulito:
        # 1.234,50 oppure 1,234.50: l'ultimo separatore è quello dei decimali
        if pulito.rfind(",") > pulito.rfind("."):
            pulito = pulito.replace(".", "").replace(",", ".")
        else:
            pulito = pulito.replace(",", "")
    else:
        pulito = pulito.replace(",", ".")
    try:
        valore = Decimal(pulito)
    except InvalidOperation:
        raise ValueError(f"«{testo}» non è un numero.") from None
    if not valore.is_finite():
        raise ValueError(f"«{testo}» non è un numero.")
    return valore


def _data(testo: str) -> date:
    for formato in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(testo.strip(), formato).date()
        except ValueError:
            continue
    raise ValueError(f"«{testo}» non è una data (usa AAAA-MM-GG o GG/MM/AAAA).")


def _intero(testo: str) -> int:
    valore = _numero(testo)
    if valore != valore.to_integral_value():
        raise ValueError(f"«{testo}» deve essere un numero intero.")
    return int(valore)


def _separatore(intestazione: str) -> str:
    return ";" if intestazione.count(";") >= intestazione.count(",") else ","


def leggi(testo: str) -> tuple[list[RigaLetta], list[ErroreRiga]]:
    """Righe lette e errori di formato. Non controlla che carta, lingua o condizione esistano."""
    testo = testo.strip("\r\n")
    if not testo.strip():
        raise ErroreCsv("Il file è vuoto.")
    prima_riga = testo.splitlines()[0]
    lettore = csv.reader(io.StringIO(testo), delimiter=_separatore(prima_riga))
    intestazioni = [cella.strip().lower() for cella in next(lettore)]
    if "carta_id" not in intestazioni and "codice" not in intestazioni:
        raise ErroreCsv("Manca la colonna «carta_id» oppure «codice».")
    for obbligatoria in ("lingua", "quantita", "costo_unitario"):
        if obbligatoria not in intestazioni:
            raise ErroreCsv(f"Manca la colonna «{obbligatoria}».")

    righe: list[RigaLetta] = []
    errori: list[ErroreRiga] = []
    for numero, celle in enumerate(lettore, start=2):
        if not any(cella.strip() for cella in celle):
            continue  # riga vuota
        if len(righe) + len(errori) >= MAX_RIGHE:
            raise ErroreCsv(f"Troppe righe (massimo {MAX_RIGHE}).")
        dati = {
            nome: (celle[i].strip() if i < len(celle) else "")
            for i, nome in enumerate(intestazioni)
        }
        try:
            righe.append(_leggi_riga(numero, dati))
        except ValueError as errore:
            errori.append(ErroreRiga(numero, str(errore)))
    return righe, errori


def _leggi_riga(numero: int, dati: dict[str, str]) -> RigaLetta:
    carta_id = _intero(dati["carta_id"]) if dati.get("carta_id") else None
    codice = dati.get("codice") or None
    if carta_id is None and codice is None:
        raise ValueError("Indica «carta_id» oppure «codice».")
    if not dati["lingua"]:
        raise ValueError("Manca la lingua.")
    if not dati["quantita"]:
        raise ValueError("Manca la quantità.")
    if not dati["costo_unitario"]:
        raise ValueError("Manca il costo per copia.")
    return RigaLetta(
        numero=numero,
        carta_id=carta_id,
        codice=codice,
        set=dati.get("set") or None,
        versione=dati.get("versione") or None,
        lingua=dati["lingua"].lower(),
        condizione=dati["condizione"].upper() if dati.get("condizione") else None,
        societa_grading=dati["societa_grading"].upper() if dati.get("societa_grading") else None,
        voto=_numero(dati["voto"]) if dati.get("voto") else None,
        quantita=_intero(dati["quantita"]),
        costo_unitario=_numero(dati["costo_unitario"]),
        spese=_numero(dati["spese"]) if dati.get("spese") else Decimal("0"),
        data_acquisto=_data(dati["data_acquisto"]) if dati.get("data_acquisto") else None,
        ubicazione=_scoperto(dati.get("ubicazione") or None),
        note=_scoperto(dati.get("note") or None),
        foil=(dati.get("foil") or "").lower() in ("si", "sì", "true", "1"),
    )
