"""privacy a tre livelli (io, amici, tutti) e codice d'invito

Revision ID: 0016
Revises: 0015
Create Date: 2026-10-29 12:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUOVE = ("valore_totale", "portafoglio", "acquisti", "wishlist", "doppioni", "attivita")


def upgrade() -> None:
    """Upgrade schema."""
    for voce in NUOVE:
        op.add_column(
            "impostazioni_privacy",
            sa.Column(voce, sa.String(length=5), server_default="io", nullable=False),
        )
    # Chi aveva acceso un interruttore voleva mostrarlo agli altri: diventa "tutti", cioè
    # quello che già succedeva. Le voci nuove (wishlist, doppioni, attività) partono "io".
    for vecchia, nuova in (
        ("valore_totale_visibile", "valore_totale"),
        ("portafoglio_visibile", "portafoglio"),
        ("acquisti_visibili", "acquisti"),
    ):
        op.execute(
            f"UPDATE impostazioni_privacy SET {nuova} = 'tutti' WHERE {vecchia} IS TRUE"  # noqa: S608
        )
        op.drop_column("impostazioni_privacy", vecchia)
    for voce in NUOVE:
        op.create_check_constraint(
            op.f(f"ck_impostazioni_privacy_{voce}_livello"),
            "impostazioni_privacy",
            f"{voce} IN ('io', 'amici', 'tutti')",
        )

    op.add_column("utenti", sa.Column("codice_invito", sa.String(length=32), nullable=True))
    op.create_unique_constraint(op.f("uq_utenti_codice_invito"), "utenti", ["codice_invito"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(op.f("uq_utenti_codice_invito"), "utenti", type_="unique")
    op.drop_column("utenti", "codice_invito")
    for vecchia, nuova in (
        ("valore_totale_visibile", "valore_totale"),
        ("portafoglio_visibile", "portafoglio"),
        ("acquisti_visibili", "acquisti"),
    ):
        op.add_column(
            "impostazioni_privacy",
            sa.Column(vecchia, sa.Boolean(), server_default=sa.false(), nullable=False),
        )
        op.execute(
            f"UPDATE impostazioni_privacy SET {vecchia} = TRUE WHERE {nuova} = 'tutti'"  # noqa: S608
        )
    for voce in NUOVE:
        op.drop_constraint(
            op.f(f"ck_impostazioni_privacy_{voce}_livello"), "impostazioni_privacy", type_="check"
        )
        op.drop_column("impostazioni_privacy", voce)
