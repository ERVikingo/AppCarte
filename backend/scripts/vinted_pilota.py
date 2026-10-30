"""Una passata del pilota Vinted (progetto privato), oppure le misure del pilota.

    python -m scripts.vinted_pilota                 # un giro sui set di VINTED_SET (default op01)
    python -m scripts.vinted_pilota --set op01 --pagine 2
    python -m scripts.vinted_pilota --per-codice            # tutto il catalogo, circa 6-8 ore
    python -m scripts.vinted_pilota --per-codice --codici 50 --pagine 3   # prova su pochi codici
    python -m scripts.vinted_pilota --per-codice --codici 20 --pausa 0,0   # prova senza pause
    python -m scripts.vinted_pilota --stato-scansione       # quanta parte del catalogo è cercata
    python -m scripts.vinted_pilota --misure        # numeri per valutare il pilota
    python -m scripts.vinted_pilota --riclassifica  # rilegge i titoli salvati, senza richieste
    python -m scripts.vinted_pilota --campione campione.csv   # annunci da controllare a mano
    python -m scripts.vinted_pilota --valuta campione.csv     # precisione dell'abbinamento

Il pilota è spento di default: serve VINTED_ABILITATO=true nel file .env. Leggi prima
docs/studio-fattibilita-ebay-vinted.md e backend/app/mercato/LEGGIMI.md.

Codici di uscita: 0 tutto bene, 2 Vinted ha bloccato (o c'è un blocco recente), 3 pilota spento.
"""

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from app.cache import CacheRedis
from app.db.sessione import nuova_sessione
from app.mercato.valutazione import esporta_campione, valuta_campione
from app.mercato.vinted import (
    PAGINE_PER_CODICE,
    VERIFICHE_PER_GIRO,
    ScaricatoreVinted,
    VintedSpento,
    esegui_passata,
    esegui_scansione,
    giochi_set_da_ambiente,
    misure,
    modalita_da_ambiente,
    riclassifica_annunci,
    stato_scansione,
)


def _giro_per_codice(
    scaricatore: ScaricatoreVinted, cache, codici: int | None, pagine: int, verifiche: int
) -> int:
    try:
        with nuova_sessione() as db:
            r = esegui_scansione(
                db, scaricatore, quanti=codici, pagine=pagine, verifiche=verifiche, cache=cache
            )
    except VintedSpento as errore:
        print(errore, file=sys.stderr)
        return 3
    print(
        f"Scansione per codice: {r.codici_cercati} codici cercati "
        f"(fino a {pagine} pagine ciascuno, {r.pagine_lette} pagine lette), {r.visti} annunci "
        f"({r.nuovi} nuovi, {r.aggiornati} aggiornati, {r.non_salvati} non salvati, "
        f"{r.rimossi} rimossi) | con codice {r.con_codice}: "
        f"{r.abbinamenti or 0} | scartati {r.scartati or 0} | "
        f"richieste {r.richieste} ({r.modalita_usata}) | ancora in coda: {r.codici_in_coda}"
    )
    print(
        f"Annunci non più visti: {r.verificati} controllati, {r.ancora_attivi} ancora in vendita, "
        f"{r.venduti} venduti (tenuti), {r.da_verificare} rimasti per il prossimo giro"
    )
    if r.fermata_per_blocco:
        print(
            "   Vinted ha bloccato (o c'è un blocco recente): mi fermo. Il lavoro fatto è salvato."
        )
        return 2
    if r.fermata_per_rete:
        print("   Troppi errori di rete: mi fermo. Il lavoro fatto è salvato, rilancia più tardi.")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--set", dest="set_codici", action="append", help="codice del set (ripetibile)"
    )
    parser.add_argument(
        "--pagine",
        type=int,
        default=None,
        help=f"pagine per ricerca (per set: VINTED_PAGINE o 5; per codice: {PAGINE_PER_CODICE})",
    )
    parser.add_argument(
        "--per-codice",
        action="store_true",
        help="cerca su Vinted tutti i codici del catalogo e controlla gli annunci non più visti",
    )
    parser.add_argument(
        "--codici",
        type=int,
        default=None,
        help="ferma il giro dopo tanti codici, per le prove (default: tutti)",
    )
    parser.add_argument(
        "--verifiche",
        type=int,
        default=int(os.environ.get("VINTED_VERIFICHE_PER_GIRO", str(VERIFICHE_PER_GIRO))),
        help="quante pagine di annunci non più visti aprire a fine giro (0 = nessuna)",
    )
    parser.add_argument(
        "--stato-scansione",
        action="store_true",
        help="quanta parte del catalogo è già stata cercata, senza richieste a Vinted",
    )
    parser.add_argument(
        "--pausa",
        metavar="MIN,MAX",
        default=None,
        help="secondi di pausa tra le richieste (default 3,5), solo per prove: 0,0 = nessuna. "
        "Senza --modalita si usa quella onesta, così al primo blocco ci si ferma",
    )
    parser.add_argument("--modalita", choices=["auto", "onesto", "browser"], default=None)
    parser.add_argument("--misure", action="store_true", help="mostra i numeri del pilota ed esci")
    parser.add_argument(
        "--riclassifica",
        action="store_true",
        help="rilegge i titoli già salvati con le regole attuali, senza richieste a Vinted",
    )
    parser.add_argument(
        "--campione",
        type=Path,
        metavar="FILE.csv",
        help="esporta un campione di annunci abbinati da controllare a mano",
    )
    parser.add_argument("--quanti", type=int, default=300, help="righe del campione")
    parser.add_argument(
        "--valuta",
        type=Path,
        metavar="FILE.csv",
        help="precisione dell'abbinamento sul campione controllato a mano",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.riclassifica:
        with nuova_sessione() as db:
            print(f"Annunci cambiati dopo la rilettura: {riclassifica_annunci(db)}")
        return 0

    if args.campione:
        with nuova_sessione() as db:
            n = esporta_campione(db, args.campione, args.quanti)
        print(f"Scritte {n} righe in {args.campione}: compila la colonna 'giusto' (s, n, ?)")
        return 0

    if args.valuta:
        print(json.dumps(valuta_campione(args.valuta), ensure_ascii=False, indent=2))
        return 0

    if args.misure:
        with nuova_sessione() as db:
            print(json.dumps(misure(db), ensure_ascii=False, indent=2))
        return 0

    if args.stato_scansione:
        with nuova_sessione() as db:
            print(json.dumps(stato_scansione(db), ensure_ascii=False, indent=2))
        return 0

    parametri_scaricatore = {}
    if args.pausa:
        try:
            minimo, massimo = (float(v) for v in args.pausa.split(","))
        except ValueError:
            parser.error("--pausa vuole due numeri separati da virgola, per esempio 0,0 o 1,2")
        if not 0 <= minimo <= massimo:
            parser.error("--pausa: il minimo non può superare il massimo e non può essere negativo")
        parametri_scaricatore["pausa"] = (minimo, massimo)
        args.modalita = args.modalita or "onesto"

    modalita = args.modalita or modalita_da_ambiente()
    cache = CacheRedis.da_ambiente()
    scaricatore = ScaricatoreVinted(modalita, **parametri_scaricatore)

    if args.per_codice:
        inizio = time.monotonic()
        esito = _giro_per_codice(
            scaricatore, cache, args.codici, args.pagine or PAGINE_PER_CODICE, args.verifiche
        )
        durata = time.monotonic() - inizio
        if scaricatore.richieste:
            print(
                f"Durata {durata:.0f} s per {scaricatore.richieste} richieste "
                f"({durata / scaricatore.richieste:.1f} s a richiesta)"
            )
        return esito

    args.pagine = args.pagine or int(os.environ.get("VINTED_PAGINE", "5"))
    bloccato = False
    try:
        with nuova_sessione() as db:
            for codice in args.set_codici or giochi_set_da_ambiente():
                r = esegui_passata(db, scaricatore, codice, pagine=args.pagine, cache=cache)
                print(
                    f"[{codice}] ricerca '{r.ricerca}': {r.pagine_lette} pagine, {r.visti} annunci "
                    f"({r.nuovi} nuovi, {r.aggiornati} aggiornati, {r.non_salvati} non salvati, "
                    f"{r.rimossi} rimossi) | con codice {r.con_codice}: "
                    f"{r.abbinamenti or 0} | "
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
