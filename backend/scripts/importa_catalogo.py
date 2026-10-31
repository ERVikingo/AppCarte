"""Importa catalogo e prezzi di un gioco da CardTrader nel database.

Esempi (nella cartella backend, con Postgres acceso, migrazioni applicate e token nel .env):

    python -m scripts.importa_catalogo --set op01       # un solo set, per provare
    python -m scripts.importa_catalogo                  # tutti i set di One Piece
    python -m scripts.importa_catalogo --gioco pokemon  # tutti i set di Pokémon (circa 860)

Si può rilanciare ogni giorno: aggiorna le carte e aggiunge il prezzo del giorno.
"""

import argparse
import sys

from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from app.db.sessione import nuova_sessione
from app.importazione.cardtrader import importa_gioco


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--gioco", default="one piece", help="nome del gioco (default: one piece)")
    parser.add_argument("--set", dest="solo_set", help="codice di un solo set (es. op01)")
    args = parser.parse_args(argv)

    with ClientCardTrader() as ct, nuova_sessione() as db:
        risultato = importa_gioco(ct, db, args.gioco, solo_set=args.solo_set, avanzamento=print)

    carte_nuove = sum(s.carte_nuove for s in risultato.set_importati)
    carte_agg = sum(s.carte_aggiornate for s in risultato.set_importati)
    prezzi = sum(s.prezzi_nuovi + s.prezzi_aggiornati for s in risultato.set_importati)
    saltati = sum(s.prodotti_saltati for s in risultato.set_importati)
    sigillati = sum(s.sigillati_nuovi for s in risultato.set_importati)
    gradate = sum(s.prezzi_gradate for s in risultato.set_importati)
    print(
        f"\nFinito: {len(risultato.set_importati)} set, {carte_nuove} carte nuove, "
        f"{carte_agg} aggiornate, {prezzi} prezzi del giorno, {sigillati} prodotti sigillati "
        f"nuovi, {gradate} prezzi di carte gradate. "
        f"Saltati {saltati} accessori (sleeves, playmat, album...)."
    )
    if risultato.errori:
        print(f"Set con errori ({len(risultato.errori)}): {', '.join(risultato.errori)}")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ErroreCardTrader as errore:
        print(f"Errore: {errore}", file=sys.stderr)
        sys.exit(1)
