"""modalità fiera: link pubblico alla lista di doppioni e cercati

Revision ID: 0012
Revises: 0011
Create Date: 2026-10-28 20:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "condivisioni_fiera",
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False),
        sa.Column(
            "creata_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_condivisioni_fiera_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("utente_id", name=op.f("pk_condivisioni_fiera")),
        sa.UniqueConstraint("token", name=op.f("uq_condivisioni_fiera_token")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("condivisioni_fiera")
