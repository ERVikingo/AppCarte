"""Pezzi in comune al salvataggio degli annunci di Vinted ed eBay.

Si tengono solo gli annunci che servono ai prezzi e si toglie ciò che non c'è più: gli scartati
(lotti, gradate...) o senza codice non si salvano, e dopo la ricerca di un codice si cancellano gli
annunci di quel codice che non sono più comparsi (venduti o tolti dal venditore).
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.db.modelli import Annuncio

# Il campo che cambia a ogni passata anche se l'annuncio è rimasto uguale
CAMPO_ULTIMA_VISTA = "ultima_vista"


def e_cambiato(annuncio: Annuncio, campi: dict[str, Any]) -> bool:
    """True se qualche campo (tranne ultima_vista) è diverso da quello salvato."""
    return any(
        getattr(annuncio, nome) != valore
        for nome, valore in campi.items()
        if nome != CAMPO_ULTIMA_VISTA
    )


def rinfresca_ultima_vista(db: Session, ids: Iterable[int], ora: datetime) -> None:
    """Segna come visti ora gli annunci rimasti uguali, con una sola istruzione per tutti.

    Aggiornarli uno per uno costa un viaggio al database ciascuno: su una pagina da 96 annunci
    sono circa 1,5 secondi, più di tutto il resto del lavoro.
    """
    ids = list(ids)
    if ids:
        db.execute(
            update(Annuncio)
            .where(Annuncio.id.in_(ids))
            .values(ultima_vista=ora)
            .execution_options(synchronize_session=False)
        )


def rimuovi_spariti(db: Session, piattaforma: str, codice: str, cercato_il: datetime) -> int:
    """Cancella gli annunci di un codice che la ricerca fatta alle `cercato_il` non ha più visto.

    Va chiamata solo se la ricerca è arrivata in fondo ai risultati: se si è fermata al limite di
    pagine, gli annunci più vecchi non sono spariti, sono solo oltre l'ultima pagina letta.
    Restituisce quanti ne ha cancellati.
    """
    risultato = db.execute(
        delete(Annuncio)
        .where(
            Annuncio.piattaforma == piattaforma,
            Annuncio.codice_estratto.ilike(f"{codice}%"),
            Annuncio.ultima_vista < cercato_il,
        )
        .execution_options(synchronize_session=False)
    )
    return risultato.rowcount
