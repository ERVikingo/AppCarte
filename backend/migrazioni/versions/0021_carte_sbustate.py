"""posizioni: carte sbustate, trovate in una bustina invece che comprate

Una carta sbustata non ha un prezzo pagato: costo zero, e il valore di oggi è tutto guadagno.

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-03 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "posizioni_portafoglio",
        sa.Column("sbustata", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("posizioni_portafoglio", "sbustata")
