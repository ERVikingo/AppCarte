"""annunci: codice estratto, motivo di scarto, ultima vista

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-27 01:50:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("annunci", sa.Column("codice_estratto", sa.String(length=40), nullable=True))
    op.add_column("annunci", sa.Column("scartato_motivo", sa.String(length=40), nullable=True))
    op.add_column(
        "annunci",
        sa.Column(
            "ultima_vista",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_annunci_codice_estratto"), "annunci", ["codice_estratto"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_annunci_codice_estratto"), table_name="annunci")
    op.drop_column("annunci", "ultima_vista")
    op.drop_column("annunci", "scartato_motivo")
    op.drop_column("annunci", "codice_estratto")
