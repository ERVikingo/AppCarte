"""ricerche_vinted: ultima ricerca su Vinted per ogni codice carta

Revision ID: 0006
Revises: 0005
Create Date: 2026-10-27 23:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "ricerche_vinted",
        sa.Column("codice", sa.String(length=40), nullable=False),
        sa.Column("ultima_ricerca", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pagine_lette", sa.Integer(), nullable=False),
        sa.Column("annunci_visti", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("codice", name=op.f("pk_ricerche_vinted")),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("ricerche_vinted")
