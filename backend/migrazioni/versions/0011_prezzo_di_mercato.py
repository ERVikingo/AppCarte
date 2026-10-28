"""prezzi_giornalieri: prezzo di mercato (mediana delle 3 offerte più basse)

Revision ID: 0011
Revises: 0010
Create Date: 2026-10-28 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "prezzi_giornalieri",
        sa.Column("prezzo_mercato", sa.Numeric(precision=12, scale=2), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("prezzi_giornalieri", "prezzo_mercato")
