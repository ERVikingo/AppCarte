"""Lettura della pagina del catalogo di Vinted: da HTML a elenco di annunci.

Si leggono solo i dati che servono ai prezzi: id, titolo, link, prezzo, condizione e marca.
Nomi utente e foto non vengono letti né salvati.

Nella pagina ogni annuncio è un link con un attributo `title` fatto così:
    "Kid wanted sp op01-051 jap, Brand: OnePiece, Condizioni: Ottime, 39.00 €, 41.65 €"
dove l'ultimo prezzo comprende la protezione acquirenti.
"""

import html
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser

URL_SITO = "https://www.vinted.it"

_ID_ANNUNCIO = re.compile(r"/items/(\d+)")
_TITOLO = re.compile(
    r"""^(?P<titolo>.*?)
        (?:,\s*Brand:\s*(?P<brand>[^,]*))?
        (?:,\s*Taglia:\s*[^,]*)?
        (?:,\s*Condizioni:\s*(?P<condizione>[^,]*))?
        ,\s*(?P<prezzo>[\d.,]+)\s*€
        (?:,\s*(?P<con_protezione>[\d.,]+)\s*€)?\s*$""",
    re.DOTALL | re.VERBOSE,
)


@dataclass(frozen=True)
class AnnuncioLetto:
    id_esterno: str
    titolo: str
    url: str
    prezzo: Decimal
    prezzo_con_protezione: Decimal | None
    condizione: str | None  # come la scrive Vinted: "Ottime", "Nuovo senza cartellino"...
    marca: str | None


def leggi_prezzo(testo: str) -> Decimal | None:
    """Converte "4.90", "1.234,50" o "1,250.00" in un numero. None se non è un prezzo."""
    t = testo.strip().replace(" ", "").replace("\xa0", "")
    if not t or not re.fullmatch(r"[\d.,]+", t):
        return None
    ultimo_punto, ultima_virgola = t.rfind("."), t.rfind(",")
    if ultimo_punto != -1 and ultima_virgola != -1:
        # il separatore decimale è quello più a destra
        decimale = "." if ultimo_punto > ultima_virgola else ","
        t = t.replace("," if decimale == "." else ".", "")
        t = t.replace(decimale, ".")
    elif ultima_virgola != -1:
        # "4,90" decimale; "1,250" migliaia
        t = t.replace(",", "." if len(t) - ultima_virgola - 1 != 3 else "")
    elif ultimo_punto != -1 and t.count(".") > 1:
        t = t.replace(".", "")  # "1.250.000"
    try:
        return Decimal(t)
    except InvalidOperation:
        return None


def leggi_titolo_completo(
    testo: str,
) -> tuple[str, str | None, str | None, Decimal, Decimal | None] | None:
    """Scompone l'attributo title: (titolo, marca, condizione, prezzo, prezzo con protezione)."""
    trovato = _TITOLO.match(html.unescape(testo).strip())
    if not trovato:
        return None
    prezzo = leggi_prezzo(trovato["prezzo"])
    if prezzo is None:
        return None
    con_protezione = leggi_prezzo(trovato["con_protezione"]) if trovato["con_protezione"] else None
    return (
        trovato["titolo"].strip(),
        (trovato["brand"] or "").strip() or None,
        (trovato["condizione"] or "").strip() or None,
        prezzo,
        con_protezione,
    )


class _CercaLink(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.link: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        dati = {k: (v or "") for k, v in attrs}
        if "item-box__overlay" in dati.get("class", ""):
            self.link.append(dati)


def leggi_pagina(contenuto: str) -> list[AnnuncioLetto]:
    """Gli annunci di una pagina del catalogo, senza doppioni e nell'ordine della pagina."""
    cerca = _CercaLink()
    cerca.feed(contenuto)
    annunci: dict[str, AnnuncioLetto] = {}
    for dati in cerca.link:
        trovato_id = _ID_ANNUNCIO.search(dati.get("href", ""))
        scomposto = leggi_titolo_completo(dati.get("title", ""))
        if not trovato_id or scomposto is None:
            continue
        id_esterno = trovato_id.group(1)
        if id_esterno in annunci:
            continue
        titolo, marca, condizione, prezzo, con_protezione = scomposto
        percorso = dati["href"].split("?")[0]
        url = percorso if percorso.startswith("http") else f"{URL_SITO}{percorso}"
        annunci[id_esterno] = AnnuncioLetto(
            id_esterno=id_esterno,
            titolo=titolo,
            url=url,
            prezzo=prezzo,
            prezzo_con_protezione=con_protezione,
            condizione=condizione,
            marca=marca,
        )
    return list(annunci.values())
