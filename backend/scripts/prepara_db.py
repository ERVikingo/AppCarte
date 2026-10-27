"""Prepara un database vuoto con un comando: crea le tabelle e, a richiesta, i dati di esempio.

Esempi (nella cartella backend, con Postgres acceso):

    python -m scripts.prepara_db                # applica le migrazioni (crea o aggiorna le tabelle)
    python -m scripts.prepara_db --esempio      # in più carica carte, prezzi e annunci di prova

Si può rilanciare quando si vuole: le migrazioni già applicate non si ripetono e i dati di
esempio si caricano solo se il database non ha ancora carte.
"""

import argparse
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.db.dati_esempio import EMAIL_UTENTE_ESEMPIO, carica_dati_esempio
from app.db.sessione import nuova_sessione

CARTELLA_BACKEND = Path(__file__).resolve().parents[1]


def applica_migrazioni() -> None:
    command.upgrade(Config(str(CARTELLA_BACKEND / "alembic.ini")), "head")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--esempio", action="store_true", help="carica anche i dati di esempio (carte, prezzi...)"
    )
    args = parser.parse_args(argv)

    applica_migrazioni()
    print("Tabelle pronte (migrazioni applicate).")

    if args.esempio:
        with nuova_sessione() as db:
            if carica_dati_esempio(db):
                print(f"Dati di esempio caricati (utente {EMAIL_UTENTE_ESEMPIO}).")
            else:
                print("Il database ha già delle carte: dati di esempio non caricati.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
