"""Client per l'API v2 di CardTrader (solo lettura).

Documentazione: https://www.cardtrader.com/it-IT/docs/api/full/reference

Limiti dichiarati da CardTrader: 200 richieste ogni 10 secondi in totale e 10 richieste al
secondo su `/marketplace/products`. Il client resta sotto il limite più stretto con una pausa
minima tra le richieste e, se riceve 429, aspetta e riprova.
"""

import json
import time
from collections.abc import Callable
from typing import Any

import httpx

from app.cache import CacheRedis
from app.config import token_cardtrader

URL_BASE = "https://api.cardtrader.com/api/v2"

# Per quanto tempo (in secondi) teniamo in cache la risposta di ciascun endpoint.
# Il catalogo cambia di rado; le offerte cambiano di continuo ma per uno storico giornaliero
# basta una fotografia di poche ore fa, e la cache evita di riscaricare tutto se un'importazione
# si interrompe e riparte.
TTL_CACHE = {
    "/games": 24 * 3600,
    "/expansions": 24 * 3600,
    "/categories": 24 * 3600,
    "/blueprints/export": 24 * 3600,
    "/marketplace/products": 3 * 3600,
}


class ErroreCardTrader(RuntimeError):
    """Errore nella chiamata a CardTrader. Il messaggio non contiene mai il token."""


class ClientCardTrader:
    def __init__(
        self,
        token: str | None = None,
        *,
        http: httpx.Client | None = None,
        url_base: str = URL_BASE,
        max_tentativi: int = 4,
        pausa_minima: float = 0.12,
        attendi: Callable[[float], None] = time.sleep,
        cache: CacheRedis | None = None,
    ):
        self._token = token if token is not None else token_cardtrader()
        self._cache = cache
        self._http = http or httpx.Client(timeout=60)
        self._url_base = url_base.rstrip("/")
        self._max_tentativi = max_tentativi
        self._pausa_minima = pausa_minima
        self._attendi = attendi
        self._ultima_richiesta = 0.0

    def __repr__(self) -> str:
        return f"ClientCardTrader(url_base={self._url_base!r})"

    def chiudi(self) -> None:
        self._http.close()

    def __enter__(self) -> "ClientCardTrader":
        return self

    def __exit__(self, *_: object) -> None:
        self.chiudi()

    def _get(self, percorso: str, params: dict[str, Any] | None = None) -> Any:
        """Legge dalla cache se possibile, altrimenti da CardTrader (e poi salva in cache)."""
        ttl = TTL_CACHE.get(percorso)
        if self._cache is None or ttl is None:
            return self._get_da_rete(percorso, params)
        # La chiave non contiene mai il token: la cache vale per chiunque usi lo stesso account.
        parametri = {k: v for k, v in sorted((params or {}).items()) if v is not None}
        chiave = f"cardtrader:{percorso}:{json.dumps(parametri, sort_keys=True)}"
        valore = self._cache.leggi(chiave)
        if valore is not None:
            return valore
        valore = self._get_da_rete(percorso, params)
        self._cache.scrivi(chiave, valore, ttl)
        return valore

    def _get_da_rete(self, percorso: str, params: dict[str, Any] | None = None) -> Any:
        parametri = {k: v for k, v in (params or {}).items() if v is not None}
        url = f"{self._url_base}{percorso}"
        intestazioni = {"Authorization": f"Bearer {self._token}"}

        for tentativo in range(1, self._max_tentativi + 1):
            trascorso = time.monotonic() - self._ultima_richiesta
            if trascorso < self._pausa_minima:
                self._attendi(self._pausa_minima - trascorso)
            self._ultima_richiesta = time.monotonic()

            try:
                risposta = self._http.get(url, params=parametri, headers=intestazioni)
            except httpx.TransportError as errore:
                if tentativo == self._max_tentativi:
                    tipo = errore.__class__.__name__
                    raise ErroreCardTrader(
                        f"Connessione a CardTrader fallita su {percorso}: {tipo}"
                    ) from None
                self._attendi(2**tentativo)
                continue

            if risposta.status_code == 200:
                return risposta.json()
            if risposta.status_code in (401, 403):
                raise ErroreCardTrader(
                    f"CardTrader ha rifiutato il token ({risposta.status_code}). "
                    "Controlla CARDTRADER_TOKEN nel file .env."
                )
            if risposta.status_code == 404:
                raise ErroreCardTrader(f"Risorsa non trovata: {percorso} {parametri}")
            if risposta.status_code == 429 or risposta.status_code >= 500:
                if tentativo == self._max_tentativi:
                    raise ErroreCardTrader(
                        f"CardTrader risponde {risposta.status_code} su {percorso} "
                        f"dopo {tentativo} tentativi."
                    )
                try:
                    attesa = float(risposta.headers.get("Retry-After", ""))
                except ValueError:
                    attesa = float(2**tentativo)
                self._attendi(attesa)
                continue
            raise ErroreCardTrader(f"Risposta inattesa {risposta.status_code} su {percorso}.")

        raise ErroreCardTrader(f"Nessuna risposta valida da {percorso}.")  # pragma: no cover

    # ---- Catalogo ----

    def giochi(self) -> list[dict]:
        """Elenco dei giochi (id, name, display_name).

        Nonostante la documentazione parli di un array, l'API risponde con `{"array": [...]}`.
        """
        risposta = self._get("/games")
        if isinstance(risposta, dict):
            return risposta.get("array", [])
        return risposta

    def espansioni(self) -> list[dict]:
        """Tutte le espansioni (id, game_id, code, name)."""
        return self._get("/expansions")

    def categorie(self, game_id: int | None = None) -> list[dict]:
        """Le categorie di prodotto (carte singole, booster, sleeves...), anche per gioco."""
        return self._get("/categories", {"game_id": game_id})

    def blueprint(self, expansion_id: int) -> list[dict]:
        """Gli articoli di un'espansione (carte ma anche bustine, sleeves...), con immagine,
        ID Cardmarket/TCGplayer e proprietà. La categoria dice se è una carta singola."""
        return self._get("/blueprints/export", {"expansion_id": expansion_id})

    # ---- Marketplace ----

    def offerte(
        self,
        *,
        expansion_id: int | None = None,
        blueprint_id: int | None = None,
        lingua: str | None = None,
        foil: bool | None = None,
    ) -> dict[str, list[dict]]:
        """Le 25 offerte più economiche per ogni carta, indicizzate per blueprint_id.

        Serve esattamente uno tra `expansion_id` e `blueprint_id`. `lingua` è il codice a due
        lettere di CardTrader (es. "it"). L'endpoint è leggermente in cache lato CardTrader.
        """
        if (expansion_id is None) == (blueprint_id is None):
            raise ValueError("Indica esattamente uno tra expansion_id e blueprint_id.")
        return self._get(
            "/marketplace/products",
            {
                "expansion_id": expansion_id,
                "blueprint_id": blueprint_id,
                "language": lingua,
                "foil": None if foil is None else str(foil).lower(),
            },
        )
