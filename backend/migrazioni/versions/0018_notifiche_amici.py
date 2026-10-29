"""notifiche tra amici: interruttori per tipo e raggruppamento degli avvisi

Revision ID: 0018
Revises: 0017
Create Date: 2026-10-29 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INTERRUTTORI = ("amicizie", "scambi", "doppioni_amici")


def upgrade() -> None:
    for nome in INTERRUTTORI:
        op.add_column(
            "preferenze_notifiche",
            sa.Column(nome, sa.Boolean(), server_default=sa.text("true"), nullable=False),
        )
    op.add_column("notifiche", sa.Column("gruppo", sa.String(length=80), nullable=True))
    op.add_column(
        "notifiche", sa.Column("n", sa.Integer(), server_default=sa.text("1"), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("notifiche", "n")
    op.drop_column("notifiche", "gruppo")
    for nome in reversed(INTERRUTTORI):
        op.drop_column("preferenze_notifiche", nome)
