"""Una passata del pilota Vinted (progetto privato), oppure le misure del pilota.

    python -m scripts.vinted_pilota                 # un giro sui set di VINTED_SET (default op01)
    python -m scripts.vinted_pilota --set op01 --pagine 2
    python -m scripts.vinted_pilota --misure        # numeri per valutare il pilota
    python -m scripts.vinted_pilota --riclassifica  # rilegge i titoli salvati, senza richieste

Il pilota è spento di default: serve VINTED_ABILITATO=true nel file .env. Leggi prima
docs/studio-fattibilita-ebay-vinted.md e backend/app/mercato/LEGGIMI.md.

Codici di uscita: 0 tutto bene, 2 Vinted ha bloccato (o c'è un blocco recente), 3 pilota spento.
"""

import argparse
import json
import logging
import os
import sys

from app.cache import CacheRedis
from app.db.sessione import nuova_sessione
from app.mercato.vinted import (
    ScaricatoreVinted,
    VintedSpento,
    esegui_passata,
    giochi_set_da_ambiente,
    misure,
    modalita_da_ambiente,
    riclassifica_annunci,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--set", dest="set_codici", action="append", help="codice del set (ripetibile)"
    )
    parser.add_argument("--pagine", type=int, default=int(os.environ.get("VINTED_PAGINE", "5")))
    parser.add_argument("--modalita", choices=["auto", "onesto", "browser"], default=None)
    parser.add_argument("--misure", action="store_true", help="mostra i numeri del pilota ed esci")
    parser.add_argument(
        "--riclassifica",
        action="store_true",
        help="rilegge i titoli già salvati con le regole attuali, senza richieste a Vinted",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.riclassifica:
        with nuova_sessione() as db:
            print(f"Annunci cambiati dopo la rilettura: {riclassifica_annunci(db)}")
        return 0

    if args.misure:
        with nuova_sessione() as db:
            print(json.dumps(misure(db), ensure_ascii=False, indent=2))
        return 0

    modalita = args.modalita or modalita_da_ambiente()
    cache = CacheRedis.da_ambiente()
    scaricatore = ScaricatoreVinted(modalita)
    bloccato = False
    try:
        with nuova_sessione() as db:
            for codice in args.set_codici or giochi_set_da_ambiente():
                r = esegui_passata(db, scaricatore, codice, pagine=args.pagine, cache=cache)
                print(
                    f"[{codice}] ricerca '{r.ricerca}': {r.pagine_lette} pagine, {r.visti} annunci "
                    f"({r.nuovi} nuovi, {r.aggiornati} aggiornati) | con codice {r.con_codice}: "
                    f"{r.abbinati_unici} carta unica, {r.ambigui} più stampe, "
                    f"{r.senza_carta} non nel database | "
                    f"scartati {r.scartati or 0} | richieste {r.richieste} ({r.modalita_usata})"
                )
                if r.fermata_per_blocco:
                    print("   Vinted ha bloccato (o c'è un blocco recente): mi fermo.")
                    bloccato = True
                    break
    except VintedSpento as errore:
        print(errore, file=sys.stderr)
        return 3
    return 2 if bloccato else 0


if __name__ == "__main__":
    sys.exit(main())
