"""Processo che resta acceso ed esegue il lavoro giornaliero all'ora stabilita.

Dopo l'import dei prezzi controlla le soglie della wishlist e manda gli avvisi di prezzo.

    python -m scripts.scheduler

Configurazione (nel file .env o nell'ambiente):

    IMPORT_ORARIO=03:30          ora di esecuzione (default 03:30)
    IMPORT_FUSO=Europe/Rome      fuso orario (default Europe/Rome)
    IMPORT_GIOCHI=one piece      giochi da aggiornare, separati da virgola
    IMPORT_AL_AVVIO=false        true = esegue subito all'avvio, oltre che all'ora stabilita

Pilota Vinted (progetto privato, spento di default; vedi backend/app/mercato/LEGGIMI.md):

    VINTED_ABILITATO=false       true = accende il pilota (interruttore)
    VINTED_ORARI=09:30,15:30,21:30   orari delle passate (2-3 al giorno)
    VINTED_SET=op01              set da seguire, separati da virgola
    VINTED_PAGINE=5              pagine da leggere per ogni passata (96 annunci a pagina)
    VINTED_MODALITA=auto         auto: onesta e, solo se bloccata, come browser; onesto; browser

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
from app.mercato import vinted
from app.notifiche import avvisi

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
    if esito.eseguito:
        lavoro_avvisi()


def lavoro_avvisi() -> None:
    """Con i prezzi nuovi: avvisa chi ha carte della wishlist sotto il prezzo target."""
    try:
        avvisi.esegui_da_ambiente()
    except Exception:
        log.exception("Controllo degli avvisi di prezzo fallito: riprovo domani")


def lavoro_vinted() -> None:
    try:
        risultati = vinted.esegui_da_ambiente()
    except vinted.VintedSpento:
        log.info("Pilota Vinted spento (VINTED_ABILITATO)")
        return
    except Exception:
        log.exception("Passata Vinted fallita: riprovo alla prossima")
        return
    for r in risultati:
        log.info(
            "Vinted %s: %s annunci (%s nuovi), %s richieste, %s",
            r.set_codice,
            r.visti,
            r.nuovi,
            r.richieste,
            "BLOCCATO" if r.fermata_per_blocco else "ok",
        )


def orari_vinted() -> list[tuple[int, int]]:
    testo = os.environ.get("VINTED_ORARI", "09:30,15:30,21:30")
    return [leggi_orario(voce) for voce in testo.split(",") if voce.strip()]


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

    if vinted.abilitato():
        for ore_v, minuti_v in orari_vinted():
            scheduler.add_job(
                lavoro_vinted,
                CronTrigger(hour=ore_v, minute=minuti_v, timezone=fuso),
                id=f"vinted_{ore_v:02d}{minuti_v:02d}",
                max_instances=1,
                coalesce=True,
                misfire_grace_time=1800,
            )
            log.info("Pianificata passata Vinted alle %02d:%02d", ore_v, minuti_v)
    else:
        log.info("Pilota Vinted spento (imposta VINTED_ABILITATO=true per accenderlo)")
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
