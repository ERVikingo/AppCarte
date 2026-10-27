"""utenti: scelte del primo avvio (giochi, lingue) e data di fine onboarding

Revision ID: 0005
Revises: 0004
Create Date: 2026-10-27 22:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("utenti", sa.Column("giochi", sa.JSON(), server_default="[]", nullable=False))
    op.add_column(
        "utenti", sa.Column("lingue_preferite", sa.JSON(), server_default="[]", nullable=False)
    )
    op.add_column(
        "utenti",
        sa.Column("onboarding_completato_il", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("utenti", "onboarding_completato_il")
    op.drop_column("utenti", "lingue_preferite")
    op.drop_column("utenti", "giochi")
