"""Lavoro giornaliero: aggiorna catalogo e prezzi di ogni gioco da CardTrader.

Ogni esecuzione scrive il prezzo del giorno di ogni carta, quindi eseguita ogni giorno costruisce
lo storico per i grafici. È sicuro lanciarla più volte nello stesso giorno: non duplica nulla.

Per non sovrapporre due esecuzioni (per esempio un lancio a mano mentre gira quello notturno)
prende un blocco su Redis. I set andati in errore vengono ritentati una volta alla fine.
"""

import logging
import os
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy.orm import Session

from app.cache import CacheRedis
from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from app.db.sessione import nuova_sessione
from app.importazione.cardtrader import importa_gioco

log = logging.getLogger(__name__)

# Dopo questo tempo un blocco rimasto per un processo morto si libera da solo.
DURATA_MASSIMA_BLOCCO = 6 * 3600


@dataclass
class EsitoLavoro:
    eseguito: bool = True  # False se un'altra esecuzione era già in corso
    set_importati: int = 0
    carte_nuove: int = 0
    prezzi: int = 0
    errori: dict[str, str] = field(default_factory=dict)  # "gioco/set" -> motivo

    @property
    def ok(self) -> bool:
        return self.eseguito and not self.errori


def esegui_import_giornaliero(
    giochi: list[str],
    *,
    crea_client: Callable[[], AbstractContextManager[ClientCardTrader]],
    crea_sessione: Callable[[], AbstractContextManager[Session]] = nuova_sessione,
    cache: CacheRedis | None = None,
    oggi: date | None = None,
    pausa_prima_di_riprovare: float = 60.0,
    attendi: Callable[[float], None] = time.sleep,
) -> EsitoLavoro:
    oggi = oggi or date.today()
    blocco = (
        cache.blocco("import_giornaliero", DURATA_MASSIMA_BLOCCO) if cache else nullcontext(True)
    )
    with blocco as ottenuto:
        if not ottenuto:
            log.warning("Import giornaliero già in corso altrove: salto questa esecuzione")
            return EsitoLavoro(eseguito=False)

        esito = EsitoLavoro()
        for gioco in giochi:
            log.info("Import giornaliero di '%s' per il %s", gioco, oggi)
            with crea_client() as ct, crea_sessione() as db:
                risultato = importa_gioco(ct, db, gioco, oggi=oggi, avanzamento=log.info)
                _somma(esito, risultato)

                if risultato.errori:
                    log.warning(
                        "Set in errore: %s. Riprovo tra %s secondi",
                        ", ".join(risultato.errori),
                        pausa_prima_di_riprovare,
                    )
                    attendi(pausa_prima_di_riprovare)
                for codice in list(risultato.errori):
                    try:
                        riuscito = importa_gioco(
                            ct, db, gioco, solo_set=codice, oggi=oggi, avanzamento=log.info
                        )
                    except ErroreCardTrader as errore:
                        esito.errori[f"{gioco}/{codice}"] = str(errore)
                        continue
                    if riuscito.errori:
                        esito.errori[f"{gioco}/{codice}"] = riuscito.errori[codice]
                    else:
                        _somma(esito, riuscito)

        log.info(
            "Import giornaliero finito: %s set, %s carte nuove, %s prezzi, %s set in errore",
            esito.set_importati,
            esito.carte_nuove,
            esito.prezzi,
            len(esito.errori),
        )
        return esito


def _somma(esito: EsitoLavoro, risultato) -> None:
    for s in risultato.set_importati:
        esito.set_importati += 1
        esito.carte_nuove += s.carte_nuove
        esito.prezzi += s.prezzi_nuovi + s.prezzi_aggiornati


def giochi_da_ambiente() -> list[str]:
    """Giochi da aggiornare: IMPORT_GIOCHI separati da virgola (default: one piece)."""
    valore = os.environ.get("IMPORT_GIOCHI", "one piece")
    return [g.strip() for g in valore.split(",") if g.strip()]


def esegui_da_ambiente() -> EsitoLavoro:
    """Esegue il lavoro con la configurazione del file .env (token, Redis, database)."""
    cache = CacheRedis.da_ambiente()
    return esegui_import_giornaliero(
        giochi_da_ambiente(),
        crea_client=lambda: ClientCardTrader(cache=cache),
        cache=cache,
    )
