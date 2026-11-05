"""wishlist e scambi: la versione foil

Una voce della wishlist può volere la foil, e una carta in uno scambio può essere la foil: resta
foil anche nel portafoglio di chi la riceve.

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-05 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "wishlist", sa.Column("foil", sa.Boolean(), server_default="false", nullable=False)
    )
    op.add_column(
        "carte_scambio", sa.Column("foil", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("carte_scambio", "foil")
    op.drop_column("wishlist", "foil")
