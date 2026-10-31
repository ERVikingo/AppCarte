"""Il backend si richiama da solo, per non farsi addormentare dal piano gratuito di Render.

Render spegne un servizio gratuito dopo 15 minuti senza richieste in arrivo. Qui ogni 10 minuti
il servizio chiama il proprio /health con l'indirizzo pubblico, così la richiesta passa dal proxy di
Render e conta come traffico. Con un indirizzo locale non servirebbe a niente.

Parte solo se Render ha impostato RENDER_EXTERNAL_URL (cioè solo online). Non può svegliare un
servizio già spento: se Render lo riavvia e nessuno lo chiama, resta fermo fino alla prima visita.

A ogni giro chiama anche le pagine che aprono quasi tutti, così le loro risposte sono già pronte
in cache e la connessione al database è già aperta quando arriva un visitatore.
"""

import asyncio
import logging
import os

import httpx

log = logging.getLogger(__name__)

# Meno dei 15 minuti di inattività dopo cui Render spegne il servizio.
INTERVALLO_SECONDI = 10 * 60
# Il tempo di far partire il servizio, prima del primo giro.
ATTESA_ALL_AVVIO = 15

# Le stesse richieste del catalogo e della home nel frontend: se cambiano là, vanno cambiate qui.
PERCORSI_DA_SCALDARE = (
    "/api/giochi",
    "/api/set?gioco=onepiece&ordina=popolari",
    "/api/rarita?gioco=onepiece",
    "/api/carte?gioco=onepiece&limite=48&offset=0&ordina=popolari&con_prezzi=true",
    "/api/carte?gioco=onepiece&ordina=prezzo_alto&prezzo_max=400&limite=8",
    "/api/carte?gioco=onepiece&rarita=Secret%20Rare&ordina=prezzo_alto&prezzo_max=150&limite=9",
)


def url_da_chiamare() -> str | None:
    """Indirizzo pubblico del servizio con /health, o None se non siamo su Render."""
    base = os.environ.get("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    return f"{base}/health" if base else None


async def ripeti_chiamata(url: str, intervallo: float = INTERVALLO_SECONDI) -> None:
    """Chiama l'indirizzo a intervalli regolari. Un errore va nel log e il giro continua."""
    base = url.removesuffix("/health")
    async with httpx.AsyncClient(timeout=30) as client:
        await asyncio.sleep(min(intervallo, ATTESA_ALL_AVVIO))
        while True:
            for indirizzo in (url, *(f"{base}{p}" for p in PERCORSI_DA_SCALDARE)):
                try:
                    risposta = await client.get(indirizzo)
                    log.debug("Auto-chiamata a %s: %s", indirizzo, risposta.status_code)
                except httpx.HTTPError:
                    log.warning("Auto-chiamata a %s non riuscita", indirizzo)
            await asyncio.sleep(intervallo)
