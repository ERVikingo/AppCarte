"""scambi tra amici: proposte, carte di ciascuna parte e storico

Revision ID: 0017
Revises: 0016
Create Date: 2026-10-29 14:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _utente(nome: str, colonna: str, nullable: bool = False) -> list:
    return [
        sa.Column(colonna, sa.Integer(), nullable=nullable),
        sa.ForeignKeyConstraint(
            [colonna], ["utenti.id"], name=op.f(f"fk_{nome}_{colonna}_utenti"), ondelete="CASCADE"
        ),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "scambi",
        sa.Column("id", sa.Integer(), nullable=False),
        *_utente("scambi", "proponente_id"),
        *_utente("scambi", "destinatario_id"),
        sa.Column("stato", sa.String(length=15), server_default="inviata", nullable=False),
        *_utente("scambi", "turno_id", nullable=True),
        sa.Column(
            "conguaglio", sa.Numeric(precision=12, scale=2), server_default="0", nullable=False
        ),
        *_utente("scambi", "conguaglio_da_id", nullable=True),
        sa.Column("nota", sa.String(length=500), nullable=True),
        sa.Column(
            "creato_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "aggiornato_il",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("concluso_il", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("proponente_id <> destinatario_id", name=op.f("ck_scambi_no_se_stessi")),
        sa.CheckConstraint(
            "stato IN ('inviata', 'controproposta', 'accettata', 'rifiutata', 'annullata')",
            name=op.f("ck_scambi_stato"),
        ),
        sa.CheckConstraint("conguaglio >= 0", name=op.f("ck_scambi_conguaglio_positivo")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_scambi")),
    )
    op.create_index("ix_scambi_proponente", "scambi", ["proponente_id"], unique=False)
    op.create_index("ix_scambi_destinatario", "scambi", ["destinatario_id"], unique=False)

    op.create_table(
        "carte_scambio",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("scambio_id", sa.Integer(), nullable=False),
        *_utente("carte_scambio", "da_utente_id"),
        sa.Column("carta_id", sa.Integer(), nullable=False),
        sa.Column("lingua", sa.String(length=10), nullable=False),
        sa.Column("condizione", sa.String(length=10), nullable=True),
        sa.Column("quantita", sa.Integer(), nullable=False),
        sa.Column("valore_unitario", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.CheckConstraint("quantita > 0", name=op.f("ck_carte_scambio_quantita_positiva")),
        sa.ForeignKeyConstraint(
            ["scambio_id"],
            ["scambi.id"],
            name=op.f("fk_carte_scambio_scambio_id_scambi"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["carta_id"], ["carte.id"], name=op.f("fk_carte_scambio_carta_id_carte")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_carte_scambio")),
    )
    op.create_index(
        op.f("ix_carte_scambio_scambio_id"), "carte_scambio", ["scambio_id"], unique=False
    )

    op.create_table(
        "eventi_scambio",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("scambio_id", sa.Integer(), nullable=False),
        *_utente("eventi_scambio", "utente_id"),
        sa.Column("azione", sa.String(length=15), nullable=False),
        sa.Column(
            "creato_il", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["scambio_id"],
            ["scambi.id"],
            name=op.f("fk_eventi_scambio_scambio_id_scambi"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_eventi_scambio")),
    )
    op.create_index(
        op.f("ix_eventi_scambio_scambio_id"), "eventi_scambio", ["scambio_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_eventi_scambio_scambio_id"), table_name="eventi_scambio")
    op.drop_table("eventi_scambio")
    op.drop_index(op.f("ix_carte_scambio_scambio_id"), table_name="carte_scambio")
    op.drop_table("carte_scambio")
    op.drop_index("ix_scambi_destinatario", table_name="scambi")
    op.drop_index("ix_scambi_proponente", table_name="scambi")
    op.drop_table("scambi")
