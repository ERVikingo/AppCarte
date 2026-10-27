"""Misura quanto è giusto l'abbinamento annuncio -> stampa, su un campione controllato a mano.

1. `--campione campione.csv` esporta gli annunci abbinati con la stampa scelta e il link.
2. Si apre il file (Excel va bene) e nella colonna `giusto` si scrive per ogni riga:
   `s` stampa giusta, `n` stampa sbagliata, `?` non si capisce nemmeno dalla foto.
3. `--valuta campione.csv` calcola la precisione per tipo di abbinamento.

Il file controllato a mano è il materiale per migliorare le regole: le righe `n` dicono dove
sbagliano. Va tenuto fuori dal repository (contiene titoli e link di annunci).
"""

import csv
import random
from collections import Counter
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.modelli import Annuncio, Carta, SetCarte
from app.mercato.stampe import ESITI_ABBINATI

COLONNE = ["id", "abbinamento", "prezzo", "titolo", "stampa_scelta", "url", "giusto"]
SEPARATORE = ";"  # come lo vuole Excel in italiano


def esporta_campione(db: Session, percorso: Path, quanti: int = 300, seme: int = 1) -> int:
    """Scrive un campione casuale di annunci abbinati da controllare a mano. Dice quante righe."""
    righe = db.execute(
        select(Annuncio, Carta, SetCarte.nome)
        .join(Carta, Carta.id == Annuncio.carta_id)
        .join(SetCarte, SetCarte.id == Carta.set_id)
        .where(
            Annuncio.piattaforma == "vinted_it",
            Annuncio.abbinamento.in_(ESITI_ABBINATI),
        )
        .order_by(Annuncio.id)
    ).all()
    scelte = random.Random(seme).sample(righe, min(quanti, len(righe)))
    with percorso.open("w", newline="", encoding="utf-8-sig") as file:
        scrittore = csv.writer(file, delimiter=SEPARATORE)
        scrittore.writerow(COLONNE)
        for annuncio, carta, nome_set in sorted(scelte, key=lambda r: r[0].id):
            stampa = " | ".join(x for x in (carta.codice, carta.versione, nome_set) if x)
            scrittore.writerow(
                [
                    annuncio.id,
                    annuncio.abbinamento,
                    annuncio.prezzo,
                    annuncio.titolo,
                    stampa,
                    annuncio.url,
                    "",
                ]
            )
    return len(scelte)


def valuta_campione(percorso: Path) -> dict[str, dict[str, float | int]]:
    """Precisione per tipo di abbinamento (e in totale) sulle righe già controllate."""
    conteggi: dict[str, Counter] = {}
    with percorso.open(newline="", encoding="utf-8-sig") as file:
        for riga in csv.DictReader(file, delimiter=SEPARATORE):
            giudizio = (riga.get("giusto") or "").strip().lower()[:1]
            if giudizio not in ("s", "n", "?"):
                continue  # riga non ancora controllata
            for chiave in (riga["abbinamento"], "totale"):
                conteggi.setdefault(chiave, Counter())[giudizio] += 1

    risultato: dict[str, dict[str, float | int]] = {}
    for chiave, c in sorted(conteggi.items(), key=lambda v: v[0] == "totale"):
        decisi = c["s"] + c["n"]
        risultato[chiave] = {
            "controllati": sum(c.values()),
            "giusti": c["s"],
            "sbagliati": c["n"],
            "non_si_capisce": c["?"],
            "precisione": round(c["s"] / decisi, 3) if decisi else 0.0,
        }
    return risultato
