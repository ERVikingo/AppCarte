"""sigillati e gradate: tipo dei prodotti, prezzi delle gradate, società e voto negli acquisti

Revision ID: 0013
Revises: 0012
Create Date: 2026-10-28 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # I prodotti già presenti sono tutti carte singole.
    op.add_column(
        "carte", sa.Column("tipo", sa.String(length=20), server_default="carta", nullable=False)
    )
    op.create_index(op.f("ix_carte_tipo"), "carte", ["tipo"], unique=False)
    op.create_check_constraint(
        op.f("ck_carte_tipo_valido"),
        "carte",
        "tipo IN ('carta', 'bustina', 'box', 'case', 'tin', 'mazzo')",
    )

    op.add_column(
        "posizioni_portafoglio", sa.Column("societa_grading", sa.String(length=20), nullable=True)
    )
    op.add_column("posizioni_portafoglio", sa.Column("voto", sa.Numeric(3, 1), nullable=True))
    op.create_check_constraint(
        op.f("ck_posizioni_portafoglio_grading_completo"),
        "posizioni_portafoglio",
        "(societa_grading IS NULL) = (voto IS NULL)",
    )
    op.create_check_constraint(
        op.f("ck_posizioni_portafoglio_voto_valido"),
        "posizioni_portafoglio",
        "voto IS NULL OR (voto >= 1 AND voto <= 10)",
    )

    op.create_table(
        "prezzi_gradate",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("carta_id", sa.Integer(), nullable=False),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("lingua", sa.String(length=10), nullable=False),
        sa.Column("societa", sa.String(length=20), nullable=False),
        sa.Column("voto", sa.Numeric(3, 1), nullable=False),
        sa.Column("fonte", sa.String(length=30), nullable=False),
        sa.Column("valuta", sa.String(length=3), nullable=False),
        sa.Column("n_offerte", sa.Integer(), nullable=False),
        sa.Column("prezzo_min", sa.Numeric(12, 2), nullable=False),
        sa.Column("prezzo_mediana", sa.Numeric(12, 2), nullable=False),
        sa.Column("prezzo_max", sa.Numeric(12, 2), nullable=False),
        sa.Column("prezzo_mercato", sa.Numeric(12, 2), nullable=True),
        sa.CheckConstraint("n_offerte >= 0", name=op.f("ck_prezzi_gradate_n_offerte_non_negativo")),
        sa.CheckConstraint(
            "prezzo_min >= 0", name=op.f("ck_prezzi_gradate_prezzo_min_non_negativo")
        ),
        sa.CheckConstraint("voto >= 1 AND voto <= 10", name=op.f("ck_prezzi_gradate_voto_valido")),
        sa.ForeignKeyConstraint(
            ["carta_id"], ["carte.id"], name=op.f("fk_prezzi_gradate_carta_id_carte")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prezzi_gradate")),
        sa.UniqueConstraint(
            "carta_id",
            "data",
            "lingua",
            "societa",
            "voto",
            "fonte",
            name="uq_prezzi_gradate_chiave",
        ),
    )
    op.create_index(
        "ix_prezzi_gradate_carta_data", "prezzi_gradate", ["carta_id", "data"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_prezzi_gradate_carta_data", table_name="prezzi_gradate")
    op.drop_table("prezzi_gradate")
    op.drop_constraint(
        op.f("ck_posizioni_portafoglio_voto_valido"), "posizioni_portafoglio", type_="check"
    )
    op.drop_constraint(
        op.f("ck_posizioni_portafoglio_grading_completo"), "posizioni_portafoglio", type_="check"
    )
    op.drop_column("posizioni_portafoglio", "voto")
    op.drop_column("posizioni_portafoglio", "societa_grading")
    op.drop_constraint(op.f("ck_carte_tipo_valido"), "carte", type_="check")
    op.drop_index(op.f("ix_carte_tipo"), table_name="carte")
    op.drop_column("carte", "tipo")
