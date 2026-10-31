"""prezzi: indice sulla data, per trovare in fretta l'ultimo giorno di un gioco

Con più giochi l'ultimo giorno con prezzi si cerca a ogni richiesta del catalogo: su milioni di
righe, senza indice, vorrebbe dire leggerle tutte.

Revision ID: 0020
Revises: 0019
Create Date: 2026-10-31 12:00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_prezzi_giornalieri_data", "prezzi_giornalieri", ["data"])


def downgrade() -> None:
    op.drop_index("ix_prezzi_giornalieri_data", table_name="prezzi_giornalieri")
