"""sicurezza: row level security attiva su tutte le tabelle, senza policy

Supabase espone lo schema `public` con le API pubbliche (chiave `anon`). Con l'RLS attiva e
nessuna policy quei ruoli non vedono né modificano nulla. Il backend si collega come ruolo
`postgres` (proprietario delle tabelle), che non è soggetto all'RLS, quindi non cambia niente per
l'app. Su un Postgres normale (locale, VPS) l'RLS attiva è innocua per lo stesso motivo.

Le tabelle create da migration future vanno aggiunte qui sotto, o con la stessa riga nella loro
migration (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`).

Revision ID: 0019
Revises: 0018
Create Date: 2026-10-29 17:00:00

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _per_ogni_tabella(istruzione: str) -> None:
    op.execute(
        f"""
        DO $$
        DECLARE t record;
        BEGIN
            FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
                EXECUTE format('{istruzione}', t.tablename);
            END LOOP;
        END $$;
        """
    )


def upgrade() -> None:
    _per_ogni_tabella("ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    _per_ogni_tabella("ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY")
