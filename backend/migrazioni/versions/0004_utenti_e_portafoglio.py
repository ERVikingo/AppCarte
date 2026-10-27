"""utenti, privacy, ubicazioni, posizioni di portafoglio e vendite

Revision ID: 0004
Revises: 0003
Create Date: 2026-10-27 21:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "utenti",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("nome", sa.String(length=100), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("attivo", sa.Boolean(), nullable=False),
        sa.Column(
            "creato_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_utenti")),
        sa.UniqueConstraint("email", name=op.f("uq_utenti_email")),
    )
    op.create_table(
        "impostazioni_privacy",
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("valore_totale_visibile", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("acquisti_visibili", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("portafoglio_visibile", sa.Boolean(), server_default="false", nullable=False),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_impostazioni_privacy_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("utente_id", name=op.f("pk_impostazioni_privacy")),
    )
    op.create_table(
        "ubicazioni",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("nome", sa.String(length=100), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "tipo IN ('raccoglitore', 'scatola', 'cassaforte', 'altro')",
            name=op.f("ck_ubicazioni_tipo_valido"),
        ),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_ubicazioni_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ubicazioni")),
        sa.UniqueConstraint("utente_id", "nome", name="uq_ubicazioni_utente_nome"),
    )
    op.create_index(op.f("ix_ubicazioni_utente_id"), "ubicazioni", ["utente_id"], unique=False)
    op.create_table(
        "posizioni_portafoglio",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("utente_id", sa.Integer(), nullable=False),
        sa.Column("carta_id", sa.Integer(), nullable=False),
        sa.Column("ubicazione_id", sa.Integer(), nullable=True),
        sa.Column("quantita", sa.Integer(), nullable=False),
        sa.Column("lingua", sa.String(length=10), nullable=False),
        sa.Column("condizione", sa.String(length=10), nullable=True),
        sa.Column("finitura", sa.String(length=30), nullable=True),
        sa.Column("costo_unitario", sa.Numeric(12, 2), nullable=False),
        sa.Column("spese", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("valuta", sa.String(length=3), nullable=False),
        sa.Column("data_acquisto", sa.Date(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "creato_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("quantita > 0", name=op.f("ck_posizioni_portafoglio_quantita_positiva")),
        sa.CheckConstraint(
            "costo_unitario >= 0", name=op.f("ck_posizioni_portafoglio_costo_non_negativo")
        ),
        sa.CheckConstraint("spese >= 0", name=op.f("ck_posizioni_portafoglio_spese_non_negative")),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utenti.id"],
            name=op.f("fk_posizioni_portafoglio_utente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["carta_id"], ["carte.id"], name=op.f("fk_posizioni_portafoglio_carta_id_carte")
        ),
        sa.ForeignKeyConstraint(
            ["ubicazione_id"],
            ["ubicazioni.id"],
            name=op.f("fk_posizioni_portafoglio_ubicazione_id_ubicazioni"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_posizioni_portafoglio")),
    )
    op.create_index(
        op.f("ix_posizioni_portafoglio_carta_id"),
        "posizioni_portafoglio",
        ["carta_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_posizioni_portafoglio_ubicazione_id"),
        "posizioni_portafoglio",
        ["ubicazione_id"],
        unique=False,
    )
    op.create_index(
        "ix_posizioni_portafoglio_utente_carta",
        "posizioni_portafoglio",
        ["utente_id", "carta_id"],
        unique=False,
    )
    op.create_table(
        "vendite",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("posizione_id", sa.Integer(), nullable=False),
        sa.Column("quantita", sa.Integer(), nullable=False),
        sa.Column("prezzo_unitario", sa.Numeric(12, 2), nullable=False),
        sa.Column("spese", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("valuta", sa.String(length=3), nullable=False),
        sa.Column("data_vendita", sa.Date(), nullable=False),
        sa.Column("piattaforma", sa.String(length=30), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint("quantita > 0", name=op.f("ck_vendite_quantita_positiva")),
        sa.CheckConstraint("prezzo_unitario >= 0", name=op.f("ck_vendite_prezzo_non_negativo")),
        sa.CheckConstraint("spese >= 0", name=op.f("ck_vendite_spese_non_negative")),
        sa.ForeignKeyConstraint(
            ["posizione_id"],
            ["posizioni_portafoglio.id"],
            name=op.f("fk_vendite_posizione_id_posizioni_portafoglio"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vendite")),
    )
    op.create_index(op.f("ix_vendite_posizione_id"), "vendite", ["posizione_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_vendite_posizione_id"), table_name="vendite")
    op.drop_table("vendite")
    op.drop_index("ix_posizioni_portafoglio_utente_carta", table_name="posizioni_portafoglio")
    op.drop_index(
        op.f("ix_posizioni_portafoglio_ubicazione_id"), table_name="posizioni_portafoglio"
    )
    op.drop_index(op.f("ix_posizioni_portafoglio_carta_id"), table_name="posizioni_portafoglio")
    op.drop_table("posizioni_portafoglio")
    op.drop_index(op.f("ix_ubicazioni_utente_id"), table_name="ubicazioni")
    op.drop_table("ubicazioni")
    op.drop_table("impostazioni_privacy")
    op.drop_table("utenti")
