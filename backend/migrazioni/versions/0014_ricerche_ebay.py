"""ricerche_ebay: ultima ricerca su eBay.it per ogni codice carta

Revision ID: 0014
Revises: 0013
Create Date: 2026-10-28 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "ricerche_ebay",
        sa.Column("codice", sa.String(length=40), nullable=False),
        sa.Column("ultima_ricerca", sa.DateTime(timezone=True), nullable=False),
        sa.Column("chiamate", sa.Integer(), nullable=False),
        sa.Column("annunci_visti", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("codice", name=op.f("pk_ricerche_ebay")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("ricerche_ebay")
