import asyncio

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.mantieni_sveglio import PERCORSI_DA_SCALDARE, ripeti_chiamata, url_da_chiamare


def test_senza_render_non_si_chiama_nessun_indirizzo(monkeypatch):
    monkeypatch.delenv("RENDER_EXTERNAL_URL", raising=False)
    assert url_da_chiamare() is None


def test_su_render_si_chiama_health_dell_indirizzo_pubblico(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://appcarte.onrender.com/")
    assert url_da_chiamare() == "https://appcarte.onrender.com/health"


def test_l_app_parte_e_si_ferma_con_il_giro_attivo(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://appcarte.onrender.com")
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200


def test_un_errore_di_rete_non_ferma_il_giro(monkeypatch):
    chiamate = []

    async def get_che_fallisce(self, url):
        chiamate.append(url)
        raise httpx.ConnectError("irraggiungibile")

    monkeypatch.setattr(httpx.AsyncClient, "get", get_che_fallisce)

    async def esegui():
        compito = asyncio.create_task(ripeti_chiamata("https://x.example/health", intervallo=0.01))
        await asyncio.sleep(0.1)
        assert not compito.done()
        compito.cancel()
        with pytest.raises(asyncio.CancelledError):
            await compito

    asyncio.run(esegui())
    assert len(chiamate) >= 2


def test_a_ogni_giro_si_scaldano_anche_le_pagine_piu_aperte(monkeypatch):
    chiamate = []

    async def get_che_risponde(self, url):
        chiamate.append(url)
        return httpx.Response(200)

    monkeypatch.setattr(httpx.AsyncClient, "get", get_che_risponde)

    async def esegui():
        compito = asyncio.create_task(ripeti_chiamata("https://x.example/health", intervallo=0.01))
        await asyncio.sleep(0.05)
        compito.cancel()
        with pytest.raises(asyncio.CancelledError):
            await compito

    asyncio.run(esegui())
    assert chiamate[0] == "https://x.example/health"
    assert chiamate[1 : 1 + len(PERCORSI_DA_SCALDARE)] == [
        f"https://x.example{p}" for p in PERCORSI_DA_SCALDARE
    ]
