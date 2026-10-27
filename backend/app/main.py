import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.carte import router as router_carte

app = FastAPI(title="TCG Portfolio Tracker")

# Indirizzi da cui il frontend può chiamare le API (separati da virgola).
origini = [
    o.strip()
    for o in os.environ.get("CORS_ORIGINS", "http://localhost:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware, allow_origins=origini, allow_methods=["GET"], allow_headers=["*"]
)

app.include_router(router_carte)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
