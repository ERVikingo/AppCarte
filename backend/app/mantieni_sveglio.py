"""Il backend si richiama da solo, per non farsi addormentare dal piano gratuito di Render.

Render spegne un servizio gratuito dopo 15 minuti senza richieste in arrivo. Qui ogni 10 minuti
il servizio chiama il proprio /health con l'indirizzo pubblico, così la richiesta passa dal proxy di
Render e conta come traffico. Con un indirizzo locale non servirebbe a niente.

Parte solo se Render ha impostato RENDER_EXTERNAL_URL (cioè solo online). Non può svegliare un
servizio già spento: se Render lo riavvia e nessuno lo chiama, resta fermo fino alla prima visita.
"""

import asyncio
import logging
import os

import httpx

log = logging.getLogger(__name__)

# Meno dei 15 minuti di inattività dopo cui Render spegne il servizio.
INTERVALLO_SECONDI = 10 * 60


def url_da_chiamare() -> str | None:
    """Indirizzo pubblico del servizio con /health, o None se non siamo su Render."""
    base = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    return f"{base}/health" if base else None


async def ripeti_chiamata(url: str, intervallo: float = INTERVALLO_SECONDI) -> None:
    """Chiama l'indirizzo a intervalli regolari. Un errore va nel log e il giro continua."""
    async with httpx.AsyncClient(timeout=30) as client:
        while True:
            await asyncio.sleep(intervallo)
            try:
                risposta = await client.get(url)
                log.debug("Auto-chiamata a %s: %s", url, risposta.status_code)
            except httpx.HTTPError:
                log.warning("Auto-chiamata a %s non riuscita", url)
