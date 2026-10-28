"""wishlist: carte desiderate con prezzo target, lingua e condizione

Revision ID: 0009
Revises: 0008
Create Date: 2026-10-28 13:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "wishlist",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("carta_id", sa.Integer(), nullable=False),
        sa.Column("lingua", sa.String(length=10), nullable=True),
        sa.Column("condizione", sa.String(length=10), nullable=True),
        sa.Column("prezzo_target", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "creato_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "prezzo_target IS NULL OR prezzo_target >= 0", name=op.f("ck_wishlist_target_positivo")
        ),
        sa.ForeignKeyConstraint(
            ["carta_id"], ["carte.id"], name=op.f("fk_wishlist_carta_id_carte")
        ),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_wishlist_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_wishlist")),
    )
    op.create_index("ix_wishlist_utente", "wishlist", ["utente_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_wishlist_utente", table_name="wishlist")
    op.drop_table("wishlist")
