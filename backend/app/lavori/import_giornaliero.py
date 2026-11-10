"""Lavoro giornaliero: aggiorna catalogo e prezzi di ogni gioco da CardTrader.

Ogni esecuzione scrive il prezzo del giorno di ogni carta, quindi eseguita ogni giorno costruisce
lo storico per i grafici. È sicuro lanciarla più volte nello stesso giorno: non duplica nulla.

Per i giochi con lo storico ridotto (STORICO_RIDOTTO, di default Pokémon: un giorno di prezzi
pesa decine di MB) dopo l'import si tiene solo l'ultimo giorno di ogni carta, più lo storico Near
Mint delle carte che qualcuno ha in portafoglio o in wishlist.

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

from sqlalchemy import and_, delete, func, not_, select, union
from sqlalchemy.orm import Session, aliased

from app.cache import CacheRedis
from app.cardtrader.client import ClientCardTrader, ErroreCardTrader
from app.db.modelli import (
    Carta,
    DesiderioWishlist,
    Gioco,
    PosizionePortafoglio,
    PrezzoFoil,
    PrezzoGiornaliero,
    SetCarte,
)
from app.db.sessione import nuova_sessione
from app.importazione.cardtrader import importa_gioco

log = logging.getLogger(__name__)

# Dopo questo tempo un blocco rimasto per un processo morto si libera da solo.
DURATA_MASSIMA_BLOCCO = 6 * 3600
CONDIZIONE_STORICO = "NM"


@dataclass
class EsitoLavoro:
    eseguito: bool = True  # False se un'altra esecuzione era già in corso
    set_importati: int = 0
    carte_nuove: int = 0
    prezzi: int = 0
    prezzi_tolti: int = 0  # storico ridotto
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
    storico_ridotto: tuple[str, ...] = (),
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

                codice = _codice_gioco_nel_db(db, gioco)
                if codice in storico_ridotto:
                    tolti = riduci_storico(db, codice)
                    esito.prezzi_tolti += tolti
                    log.info("Storico ridotto di '%s': tolte %s righe di prezzo", codice, tolti)

        log.info(
            "Import giornaliero finito: %s set, %s carte nuove, %s prezzi (%s tolti), "
            "%s set in errore",
            esito.set_importati,
            esito.carte_nuove,
            esito.prezzi,
            esito.prezzi_tolti,
            len(esito.errori),
        )
        return esito


def _somma(esito: EsitoLavoro, risultato) -> None:
    for s in risultato.set_importati:
        esito.set_importati += 1
        esito.carte_nuove += s.carte_nuove
        esito.prezzi += s.prezzi_nuovi + s.prezzi_aggiornati


def _codice_gioco_nel_db(db: Session, nome: str) -> str:
    """ "one piece" (come lo chiama CardTrader) -> "onepiece" (il nostro codice), se c'è."""
    compatto = nome.replace(" ", "").replace("é", "e").lower()
    for codice in db.scalars(select(Gioco.codice)):
        if codice.replace(" ", "").lower() == compatto:
            return codice
    return compatto


def riduci_storico(db: Session, codice_gioco: str) -> int:
    """Toglie i prezzi dei giorni passati di un gioco: di ogni carta resta il suo ultimo giorno
    (anche se oggi il suo set è andato in errore) e, per le carte in un portafoglio o in una
    wishlist, lo storico Near Mint che fa il loro grafico. Restituisce le righe tolte."""
    carte_del_gioco = (
        select(Carta.id)
        .join(SetCarte, SetCarte.id == Carta.set_id)
        .join(Gioco, Gioco.id == SetCarte.gioco_id)
        .where(Gioco.codice == codice_gioco)
    )
    usate = union(select(PosizionePortafoglio.carta_id), select(DesiderioWishlist.carta_id))
    tolte = 0
    # I prezzi foil pesano come gli altri, e della foil conta lo stesso storico.
    for modello in (PrezzoGiornaliero, PrezzoFoil):
        altro = aliased(modello)
        ultimo_della_carta = (
            select(func.max(altro.data)).where(altro.carta_id == modello.carta_id).scalar_subquery()
        )
        risultato = db.execute(
            delete(modello)
            .where(
                modello.carta_id.in_(carte_del_gioco),
                modello.data < ultimo_della_carta,
                not_(
                    and_(
                        modello.condizione == CONDIZIONE_STORICO,
                        modello.carta_id.in_(usate),
                    )
                ),
            )
            .execution_options(synchronize_session=False)
        )
        tolte += risultato.rowcount or 0
    db.commit()
    return tolte


def storico_ridotto_da_ambiente() -> tuple[str, ...]:
    """Giochi con lo storico ridotto: STORICO_RIDOTTO, codici separati da virgola (default
    pokemon; in produzione anche lorcana). Vuoto = storico completo per tutti."""
    valore = os.environ.get("STORICO_RIDOTTO", "pokemon")
    return tuple(g.strip().lower() for g in valore.split(",") if g.strip())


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
        storico_ridotto=storico_ridotto_da_ambiente(),
    )
