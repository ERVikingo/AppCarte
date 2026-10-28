"""foto profilo degli utenti

Revision ID: 0008
Revises: 0007
Create Date: 2026-10-28 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "foto_profilo",
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("chiave", sa.String(length=64), nullable=False),
        sa.Column("tipo", sa.String(length=40), nullable=False),
        sa.Column("contenuto", sa.LargeBinary(), nullable=False),
        sa.Column(
            "aggiornata_il",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_foto_profilo_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("utente_id", name=op.f("pk_foto_profilo")),
        sa.UniqueConstraint("chiave", name=op.f("uq_foto_profilo_chiave")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("foto_profilo")
