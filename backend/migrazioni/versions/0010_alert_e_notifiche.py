"""alert di prezzo: notifiche, dispositivi push e preferenze

Revision ID: 0010
Revises: 0009
Create Date: 2026-10-28 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("wishlist", sa.Column("avvisato_il", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "wishlist", sa.Column("prezzo_avvisato", sa.Numeric(precision=12, scale=2), nullable=True)
    )
    op.create_table(
        "preferenze_notifiche",
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("avvisi_prezzo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("nuovi_ribassi", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("push", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("email", sa.Boolean(), server_default="false", nullable=False),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_preferenze_notifiche_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("utente_id", name=op.f("pk_preferenze_notifiche")),
    )
    op.create_table(
        "iscrizioni_push",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("endpoint", sa.String(length=1000), nullable=False),
        sa.Column("p256dh", sa.String(length=200), nullable=False),
        sa.Column("auth", sa.String(length=100), nullable=False),
        sa.Column("dispositivo", sa.String(length=200), nullable=True),
        sa.Column(
            "creata_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_iscrizioni_push_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_iscrizioni_push")),
        sa.UniqueConstraint("endpoint", name=op.f("uq_iscrizioni_push_endpoint")),
    )
    op.create_index("ix_iscrizioni_push_utente", "iscrizioni_push", ["utente_id"], unique=False)
    op.create_table(
        "notifiche",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("titolo", sa.String(length=200), nullable=False),
        sa.Column("testo", sa.String(length=500), nullable=False),
        sa.Column("url", sa.String(length=300), nullable=True),
        sa.Column("carta_id", sa.Integer(), nullable=True),
        sa.Column("letta_il", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "creata_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["carta_id"],
            ["carte.id"],
            name=op.f("fk_notifiche_carta_id_carte"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_notifiche_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifiche")),
    )
    op.create_index(
        "ix_notifiche_utente_creata", "notifiche", ["utente_id", "creata_il"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_notifiche_utente_creata", table_name="notifiche")
    op.drop_table("notifiche")
    op.drop_index("ix_iscrizioni_push_utente", table_name="iscrizioni_push")
    op.drop_table("iscrizioni_push")
    op.drop_table("preferenze_notifiche")
    op.drop_column("wishlist", "prezzo_avvisato")
    op.drop_column("wishlist", "avvisato_il")
