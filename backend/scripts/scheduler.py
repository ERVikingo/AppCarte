"""Processo che resta acceso ed esegue il lavoro giornaliero all'ora stabilita.

    python -m scripts.scheduler

Configurazione (nel file .env o nell'ambiente):

    IMPORT_ORARIO=03:30          ora di esecuzione (default 03:30)
    IMPORT_FUSO=Europe/Rome      fuso orario (default Europe/Rome)
    IMPORT_GIOCHI=one piece      giochi da aggiornare, separati da virgola
    IMPORT_AL_AVVIO=false        true = esegue subito all'avvio, oltre che all'ora stabilita

Un errore in una esecuzione va nel log e non ferma il processo: si riprova il giorno dopo.
"""

import logging
import os
import sys
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

from app.config import RADICE_PROGETTO  # noqa: F401  (carica il file .env)
from app.lavori.import_giornaliero import esegui_da_ambiente

log = logging.getLogger("scheduler")


def leggi_orario(testo: str) -> tuple[int, int]:
    try:
        ore, minuti = testo.strip().split(":")
        ore, minuti = int(ore), int(minuti)
    except ValueError:
        raise ValueError(
            f"IMPORT_ORARIO '{testo}' non valido: usa il formato HH:MM, es. 03:30"
        ) from None
    if not (0 <= ore <= 23 and 0 <= minuti <= 59):
        raise ValueError(f"IMPORT_ORARIO '{testo}' non valido: ore 0-23, minuti 0-59")
    return ore, minuti


def lavoro() -> None:
    try:
        esito = esegui_da_ambiente()
    except Exception:
        log.exception("Import giornaliero fallito: riprovo alla prossima esecuzione")
        return
    if not esito.ok and esito.eseguito:
        log.warning("Import giornaliero finito con errori su: %s", ", ".join(esito.errori))


def crea_scheduler() -> BlockingScheduler:
    ore, minuti = leggi_orario(os.environ.get("IMPORT_ORARIO", "03:30"))
    fuso = ZoneInfo(os.environ.get("IMPORT_FUSO", "Europe/Rome"))
    scheduler = BlockingScheduler(timezone=fuso)
    scheduler.add_job(
        lavoro,
        CronTrigger(hour=ore, minute=minuti, timezone=fuso),
        id="import_giornaliero",
        max_instances=1,  # mai due esecuzioni insieme
        coalesce=True,  # se il processo è rimasto fermo, non recupera tutte le esecuzioni perse
        misfire_grace_time=3600,  # se parte con meno di un'ora di ritardo, esegue comunque
    )
    log.info("Pianificato import giornaliero alle %02d:%02d (%s)", ore, minuti, fuso)
    return scheduler


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        scheduler = crea_scheduler()
    except ValueError as errore:
        raise SystemExit(str(errore)) from None
    if os.environ.get("IMPORT_AL_AVVIO", "").strip().lower() in ("1", "true", "si", "sì"):
        lavoro()
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Scheduler fermato")
    return 0


if __name__ == "__main__":
    sys.exit(main())
