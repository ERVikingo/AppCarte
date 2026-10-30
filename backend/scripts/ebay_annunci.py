"""Annunci attivi di eBay.it con l'API ufficiale Browse.

    python -m scripts.ebay_annunci --codice OP01-051        # prova su una carta sola
    python -m scripts.ebay_annunci --scansione              # un giro sul catalogo (care per prime)
    python -m scripts.ebay_annunci --scansione --codici 200 # solo i primi 200 codici
    python -m scripts.ebay_annunci --stato                  # quanta parte del catalogo è cercata

Servono EBAY_CLIENT_ID ed EBAY_CLIENT_SECRET nel file .env (chiavi di produzione da
developer.ebay.com). Le chiamate di oggi si fermano da sole a EBAY_CHIAMATE_AL_GIORNO (4000).

Codici di uscita: 0 tutto bene, 2 errore di eBay o chiamate finite, 3 mancano le chiavi.
"""

import argparse
import logging
import sys
from datetime import UTC, datetime

from sqlalchemy import select

from app.db.modelli import Annuncio
from app.db.sessione import nuova_sessione
from app.mercato.abbinamento import estrai_codici
from app.mercato.ebay import (
    PIATTAFORMA,
    ClienteEbay,
    EbaySpento,
    ErroreEbay,
    RisultatoEbay,
    cerca_codice,
    esegui_scansione,
    stato_scansione,
)
from app.mercato.vinted import MemoriaStampe, riclassifica_annunci


def _stampa_risultato(r: RisultatoEbay) -> None:
    print(
        f"Codici cercati: {r.codici_cercati} (ancora in coda: {r.codici_in_coda}), "
        f"chiamate: {r.chiamate}"
    )
    print(
        f"Annunci letti: {r.visti} · nuovi {r.nuovi} · aggiornati {r.aggiornati} · "
        f"non salvati {r.non_salvati} · rimossi {r.rimossi}"
    )
    print(f"Con un codice carta: {r.con_codice} · abbinamenti: {r.abbinamenti or '—'}")
    print(f"Scartati: {r.scartati or '—'}")
    if r.fermata_per_limite:
        print("Mi sono fermato: le chiamate di oggi sono finite. Si riprende domani.")


def _prova_codice(cliente: ClienteEbay, codice: str) -> int:
    codice = codice.strip().upper()
    if not estrai_codici(codice):
        print(f"«{codice}» non sembra un codice carta (es. OP01-051).", file=sys.stderr)
        return 2
    risultato = RisultatoEbay()
    with nuova_sessione() as db:
        cerca_codice(db, cliente, codice, risultato, MemoriaStampe(), datetime.now(UTC))
        risultato.chiamate = cliente.chiamate
        db.commit()
        _stampa_risultato(risultato)
        annunci = db.scalars(
            select(Annuncio)
            .where(
                Annuncio.piattaforma == PIATTAFORMA,
                Annuncio.codice_estratto == codice,
                Annuncio.scartato_motivo.is_(None),
            )
            .order_by(Annuncio.prezzo)
            .limit(10)
        ).all()
    print(f"\nI 10 annunci più economici per {codice} ({len(annunci)} mostrati):")
    for a in annunci:
        spedizione = f" + {a.spedizione} € sped." if a.spedizione is not None else ""
        print(f"  {a.prezzo} €{spedizione} · {a.titolo[:70]} · {a.abbinamento or 'senza stampa'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    # La console di Windows non sa stampare ogni carattere dei titoli (★, emoji...)
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    gruppo = parser.add_mutually_exclusive_group(required=True)
    gruppo.add_argument("--codice", help="cerca un solo codice carta, es. OP01-051")
    gruppo.add_argument("--scansione", action="store_true", help="un giro sul catalogo")
    gruppo.add_argument("--stato", action="store_true", help="quanta parte del catalogo è cercata")
    gruppo.add_argument(
        "--riclassifica",
        action="store_true",
        help="rilegge i titoli già salvati con le regole attuali, senza chiamate a eBay",
    )
    parser.add_argument("--codici", type=int, default=1000, help="quanti codici al massimo")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.riclassifica:
        with nuova_sessione() as db:
            print(f"Annunci cambiati dopo la rilettura: {riclassifica_annunci(db, PIATTAFORMA)}")
        return 0

    if args.stato:
        with nuova_sessione() as db:
            for chiave, valore in stato_scansione(db).items():
                print(f"{chiave}: {valore}")
        return 0

    try:
        with ClienteEbay.da_ambiente() as cliente:
            if args.codice:
                return _prova_codice(cliente, args.codice)
            with nuova_sessione() as db:
                _stampa_risultato(esegui_scansione(db, cliente, quanti=args.codici))
            return 0
    except EbaySpento as errore:
        print(f"{errore}. Vedi docs/studio-fattibilita-ebay-vinted.md.", file=sys.stderr)
        return 3
    except ErroreEbay as errore:
        print(f"Errore: {errore}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
