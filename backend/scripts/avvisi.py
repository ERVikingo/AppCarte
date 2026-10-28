"""Controlla UNA volta le soglie della wishlist e manda gli avvisi di prezzo.

    python -m scripts.avvisi

Di solito gira da solo dopo l'import giornaliero (scripts.scheduler o scripts.job_giornaliero);
lanciarlo a mano serve per provare. Non ripete avvisi già mandati.
"""

import logging
import sys

from app.config import RADICE_PROGETTO  # noqa: F401  (carica il file .env)
from app.notifiche.avvisi import esegui_da_ambiente


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    esito = esegui_da_ambiente()
    print(f"{esito.avvisi} avvisi, {esito.push} push, {esito.email} email")
    return 0


if __name__ == "__main__":
    sys.exit(main())
