"""carte foil: prezzi a parte e versione foil negli acquisti

In Lorcana la stessa carta esiste normale e foil, e la foil può costare anche il triplo. I prezzi
foil stanno in una tabella loro, così chi legge i prezzi di una carta non li confonde. Le carte
che esistono solo foil (Enchanted, Epic, Iconic...) non cambiano: la foil è la carta.

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-05 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "carte",
        sa.Column("foil_a_parte", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column(
        "posizioni_portafoglio",
        sa.Column("foil", sa.Boolean(), server_default="false", nullable=False),
    )
    op.create_table(
        "prezzi_foil",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("carta_id", sa.Integer(), nullable=False),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("lingua", sa.String(length=10), nullable=False),
        sa.Column("condizione", sa.String(length=10), nullable=True),
        sa.Column("condizione_originale", sa.String(length=40), nullable=False),
        sa.Column("fonte", sa.String(length=30), nullable=False),
        sa.Column("valuta", sa.String(length=3), nullable=False),
        sa.Column("n_offerte", sa.Integer(), nullable=False),
        sa.Column("prezzo_min", sa.Numeric(12, 2), nullable=False),
        sa.Column("prezzo_mediana", sa.Numeric(12, 2), nullable=False),
        sa.Column("prezzo_max", sa.Numeric(12, 2), nullable=False),
        sa.Column("prezzo_mercato", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint("n_offerte >= 0", name=op.f("ck_prezzi_foil_n_offerte_non_negativo")),
        sa.CheckConstraint("prezzo_min >= 0", name=op.f("ck_prezzi_foil_prezzo_min_non_negativo")),
        sa.ForeignKeyConstraint(
            ["carta_id"], ["carte.id"], name=op.f("fk_prezzi_foil_carta_id_carte")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prezzi_foil")),
        sa.UniqueConstraint(
            "carta_id",
            "data",
            "lingua",
            "condizione_originale",
            "fonte",
            name="uq_prezzi_foil_chiave",
        ),
    )
    op.create_index("ix_prezzi_foil_carta_data", "prezzi_foil", ["carta_id", "data"], unique=False)
    # Come tutte le tabelle: le API pubbliche di Supabase non la devono leggere (vedi 0019).
    op.execute("ALTER TABLE public.prezzi_foil ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    op.drop_index("ix_prezzi_foil_carta_data", table_name="prezzi_foil")
    op.drop_table("prezzi_foil")
    op.drop_column("posizioni_portafoglio", "foil")
    op.drop_column("carte", "foil_a_parte")
