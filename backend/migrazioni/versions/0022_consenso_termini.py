"""consenso a termini e informativa: quando e quale versione

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-03 21:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022"
down_revision: str | Sequence[str] | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "utenti", sa.Column("termini_accettati_il", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("utenti", sa.Column("versione_termini", sa.String(length=20), nullable=True))


def downgrade() -> None:
    op.drop_column("utenti", "versione_termini")
    op.drop_column("utenti", "termini_accettati_il")
