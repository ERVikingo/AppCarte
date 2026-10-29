"""username unico, amicizie e blocchi

Revision ID: 0015
Revises: 0014
Create Date: 2026-10-29 10:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("utenti") as batch:
        batch.add_column(sa.Column("username", sa.String(length=20), nullable=True))
        batch.create_unique_constraint(op.f("uq_utenti_username"), ["username"])

    op.create_table(
        "amicizie",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("richiedente_id", sa.Integer(), nullable=False),
        sa.Column("destinatario_id", sa.Integer(), nullable=False),
        sa.Column("stato", sa.String(length=10), server_default="in_attesa", nullable=False),
        sa.Column(
            "creata_il", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "aggiornata_il",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "richiedente_id <> destinatario_id", name=op.f("ck_amicizie_no_se_stessi")
        ),
        sa.CheckConstraint(
            "stato IN ('in_attesa', 'accettata', 'rifiutata')", name=op.f("ck_amicizie_stato")
        ),
        sa.ForeignKeyConstraint(
            ["destinatario_id"],
            ["utenti.id"],
            name=op.f("fk_amicizie_destinatario_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["richiedente_id"],
            ["utenti.id"],
            name=op.f("fk_amicizie_richiedente_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_amicizie")),
    )
    op.create_index(op.f("ix_amicizie_destinatario_id"), "amicizie", ["destinatario_id"])
    op.create_index(op.f("ix_amicizie_richiedente_id"), "amicizie", ["richiedente_id"])

    op.create_table(
        "blocchi",
        sa.Column("bloccante_id", sa.Integer(), nullable=False),
        sa.Column("bloccato_id", sa.Integer(), nullable=False),
        sa.Column(
            "creato_il", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("bloccante_id <> bloccato_id", name=op.f("ck_blocchi_no_se_stessi")),
        sa.ForeignKeyConstraint(
            ["bloccante_id"],
            ["utenti.id"],
            name=op.f("fk_blocchi_bloccante_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["bloccato_id"],
            ["utenti.id"],
            name=op.f("fk_blocchi_bloccato_id_utenti"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("bloccante_id", "bloccato_id", name=op.f("pk_blocchi")),
    )
    op.create_index(op.f("ix_blocchi_bloccato_id"), "blocchi", ["bloccato_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_blocchi_bloccato_id"), table_name="blocchi")
    op.drop_table("blocchi")
    op.drop_index(op.f("ix_amicizie_richiedente_id"), table_name="amicizie")
    op.drop_index(op.f("ix_amicizie_destinatario_id"), table_name="amicizie")
    op.drop_table("amicizie")
    with op.batch_alter_table("utenti") as batch:
        batch.drop_constraint(op.f("uq_utenti_username"), type_="unique")
        batch.drop_column("username")
