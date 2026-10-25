"""Configurazione letta dall'ambiente (file .env nella radice del progetto)."""

import os
from pathlib import Path

from dotenv import load_dotenv

RADICE_PROGETTO = Path(__file__).resolve().parents[2]

# Le variabili già presenti nell'ambiente hanno la precedenza sul file .env.
load_dotenv(RADICE_PROGETTO / ".env", override=False)


def url_database() -> str:
    """URL del database, con il driver psycopg 3 che usiamo."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "DATABASE_URL non è impostato. Copia .env.example in .env nella radice del progetto."
        )
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


def token_cardtrader() -> str:
    """Token API di CardTrader. Non viene mai stampato né registrato nei log."""
    token = os.environ.get("CARDTRADER_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "CARDTRADER_TOKEN non è impostato. Copia .env.example in .env nella radice "
            "del progetto e inserisci il tuo token CardTrader."
        )
    return token
