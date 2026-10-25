"""Configurazione letta dall'ambiente (file .env nella radice del progetto)."""

import os
from pathlib import Path

from dotenv import load_dotenv

RADICE_PROGETTO = Path(__file__).resolve().parents[2]

# Le variabili già presenti nell'ambiente hanno la precedenza sul file .env.
load_dotenv(RADICE_PROGETTO / ".env", override=False)


def token_cardtrader() -> str:
    """Token API di CardTrader. Non viene mai stampato né registrato nei log."""
    token = os.environ.get("CARDTRADER_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "CARDTRADER_TOKEN non è impostato. Copia .env.example in .env nella radice "
            "del progetto e inserisci il tuo token CardTrader."
        )
    return token
