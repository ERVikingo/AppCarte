"""Pulizia una tantum degli annunci già salvati: toglie quelli che non servono ai prezzi.

    python -m scripts.pulisci_annunci             # solo conta, non cancella niente
    python -m scripts.pulisci_annunci --esegui    # cancella (in una sola transazione)

Cancella:
  - gli annunci scartati (lotti, gradate, sigillati...) e quelli senza codice o senza stampa
    riconosciuta: da ora non si salvano più;
  - gli annunci non più visti dopo una ricerca completa del loro codice (venduti o tolti).

Restano gli annunci abbinati a una carta e quelli "incerti" (codice noto, stampa non decisa).
Prima controlla con la modalità che conta: lo script lavora sul database di DATABASE_URL e
scrive all'inizio quale è.
"""

import argparse
import re
import sys
from datetime import UTC, datetime

from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import url_database
from app.db.modelli import Annuncio, RicercaEbay, RicercaVinted
from app.db.sessione import nuova_sessione
from app.mercato import ebay, vinted

PEZZO = 5000  # quanti id si cancellano per istruzione


def _da_scartare():
    """Annunci che non servono: scartati o senza una stampa riconosciuta (abbinamento vuoto)."""
    return or_(Annuncio.scartato_motivo.is_not(None), Annuncio.abbinamento.is_(None))


def _base(codice: str) -> str:
    """OP01-064b -> OP01-064: la ricerca di un codice porta anche le sue stampe con la lettera."""
    return re.sub(r"[A-Za-z]+$", "", codice).upper()


def _ids_spariti(db: Session, piattaforma: str, ricerche: dict[str, datetime]) -> list[int]:
    """Annunci di cui una ricerca completa del loro codice, fatta dopo l'ultima volta che si
    erano visti, non ha trovato traccia. Si fa in Python: un confronto tra tutte le righe in SQL
    sarebbe lentissimo."""
    ids = []
    righe = db.execute(
        select(Annuncio.id, Annuncio.codice_estratto, Annuncio.ultima_vista).where(
            Annuncio.piattaforma == piattaforma,
            ~_da_scartare(),
            Annuncio.codice_estratto.is_not(None),
        )
    )
    for id_, codice, ultima_vista in righe:
        cercato_il = ricerche.get(_base(codice))
        if cercato_il is None:
            continue
        if ultima_vista.tzinfo is None:
            ultima_vista = ultima_vista.replace(tzinfo=UTC)
        if cercato_il > ultima_vista:
            ids.append(id_)
    return ids


def _ricerche_complete(db: Session) -> dict[str, dict[str, datetime]]:
    """Per piattaforma: codice -> quando è stato cercato, solo se la ricerca è arrivata in fondo."""

    def con_fuso(quando: datetime) -> datetime:
        return quando if quando.tzinfo else quando.replace(tzinfo=UTC)

    return {
        vinted.PIATTAFORMA: {
            r.codice.upper(): con_fuso(r.ultima_ricerca)
            for r in db.scalars(
                select(RicercaVinted).where(RicercaVinted.pagine_lette < vinted.PAGINE_PER_CODICE)
            )
        },
        ebay.PIATTAFORMA: {
            r.codice.upper(): con_fuso(r.ultima_ricerca)
            for r in db.scalars(
                select(RicercaEbay).where(RicercaEbay.chiamate < ebay.PAGINE_PER_CODICE)
            )
        },
    }


def _conta(db: Session, condizione) -> int:
    domanda: Select = select(func.count()).select_from(Annuncio).where(condizione)
    return db.scalar(domanda) or 0


def piano(db: Session) -> dict[str, int]:
    """Quanti annunci verrebbero cancellati, senza cancellare niente."""
    ricerche = _ricerche_complete(db)
    return {
        "da_scartare": _conta(db, _da_scartare()),
        "spariti_vinted": len(_ids_spariti(db, vinted.PIATTAFORMA, ricerche[vinted.PIATTAFORMA])),
        "spariti_ebay": len(_ids_spariti(db, ebay.PIATTAFORMA, ricerche[ebay.PIATTAFORMA])),
        "totali_ora": _conta(db, Annuncio.id.is_not(None)),
    }


def _cancella_per_id(db: Session, ids: list[int]) -> int:
    for i in range(0, len(ids), PEZZO):
        db.execute(delete(Annuncio).where(Annuncio.id.in_(ids[i : i + PEZZO])))
    return len(ids)


def esegui(db: Session) -> dict[str, int]:
    """Cancella e conferma. Prima gli scartati, poi gli spariti dei giri completi."""
    ricerche = _ricerche_complete(db)
    risultato = {"da_scartare": db.execute(delete(Annuncio).where(_da_scartare())).rowcount}
    for chiave, piattaforma in (
        ("spariti_vinted", vinted.PIATTAFORMA),
        ("spariti_ebay", ebay.PIATTAFORMA),
    ):
        risultato[chiave] = _cancella_per_id(
            db, _ids_spariti(db, piattaforma, ricerche[piattaforma])
        )
    db.commit()
    risultato["totali_ora"] = _conta(db, Annuncio.id.is_not(None))
    return risultato


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--esegui", action="store_true", help="cancella davvero (senza, conta e basta)"
    )
    args = parser.parse_args(argv)

    url = make_url(url_database())
    print(f"Database: utente {url.username} su {url.host}/{url.database}")
    with nuova_sessione() as db:
        previsti = piano(db)
        print(f"Annunci ora: {previsti['totali_ora']}")
        print(f"  da scartare (non servono ai prezzi): {previsti['da_scartare']}")
        print(f"  non più visti su Vinted dopo una ricerca completa: {previsti['spariti_vinted']}")
        print(f"  non più visti su eBay dopo una ricerca completa: {previsti['spariti_ebay']}")
        if not args.esegui:
            print("Non ho cancellato niente. Per cancellare: --esegui")
            return 0
        fatto = esegui(db)
        print(
            f"Cancellati {fatto['da_scartare']} + {fatto['spariti_vinted']} + "
            f"{fatto['spariti_ebay']}. Annunci rimasti: {fatto['totali_ora']}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
