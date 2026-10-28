"""Esegue UNA volta il lavoro giornaliero (import di catalogo e prezzi) e termina.

    python -m scripts.job_giornaliero

Serve per chi vuole lanciarlo da fuori: il cron del servizio di hosting o l'Utilità di
pianificazione di Windows. Esce con codice 0 se tutto è andato bene, 1 se qualche set è in errore.
Per averlo schedulato da solo ogni giorno senza servizi esterni usa invece scripts.scheduler.
"""

import logging
import sys

from app.lavori.import_giornaliero import esegui_da_ambiente
from app.notifiche import avvisi


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    esito = esegui_da_ambiente()
    if not esito.eseguito:
        return 0  # un'altra esecuzione è già in corso: non è un errore
    avvisi.esegui_da_ambiente()  # con i prezzi nuovi, gli avvisi della wishlist
    return 0 if esito.ok else 1


if __name__ == "__main__":
    sys.exit(main())
