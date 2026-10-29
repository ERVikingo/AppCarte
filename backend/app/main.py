import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.accesso import router as router_accesso
from app.api.accesso import router_foto
from app.api.amicizie import router as router_amicizie
from app.api.amicizie import router_inviti
from app.api.carte import router as router_carte
from app.api.confronti import router as router_confronti
from app.api.fiera import router as router_fiera
from app.api.notifiche import router as router_notifiche
from app.api.portafoglio import router as router_portafoglio
from app.api.portafoglio_csv import router as router_portafoglio_csv
from app.api.profili import router as router_profili
from app.api.scambi import router as router_scambi
from app.api.ubicazioni import router as router_ubicazioni
from app.api.wishlist import router as router_wishlist
from app.mantieni_sveglio import ripeti_chiamata, url_da_chiamare


@asynccontextmanager
async def ciclo_di_vita(_: FastAPI):
    # Su Render (piano gratuito) il servizio si richiama da solo per non addormentarsi.
    url = url_da_chiamare()
    compito = asyncio.create_task(ripeti_chiamata(url)) if url else None
    try:
        yield
    finally:
        if compito:
            compito.cancel()


app = FastAPI(title="TCG Portfolio Tracker", lifespan=ciclo_di_vita)

# Indirizzi da cui il frontend può chiamare le API (separati da virgola).
origini = [
    o.strip()
    for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origini,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(router_carte)
app.include_router(router_accesso)
app.include_router(router_foto)
app.include_router(router_portafoglio)
app.include_router(router_portafoglio_csv)
app.include_router(router_ubicazioni)
app.include_router(router_wishlist)
app.include_router(router_notifiche)
app.include_router(router_fiera)
app.include_router(router_confronti)
app.include_router(router_scambi)
app.include_router(router_amicizie)
app.include_router(router_inviti)
app.include_router(router_profili)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
