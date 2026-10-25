"""Client per l'API v2 di CardTrader (solo lettura).

Documentazione: https://www.cardtrader.com/it-IT/docs/api/full/reference

Limiti dichiarati da CardTrader: 200 richieste ogni 10 secondi in totale e 10 richieste al
secondo su `/marketplace/products`. Il client resta sotto il limite più stretto con una pausa
minima tra le richieste e, se riceve 429, aspetta e riprova.
"""

import time
from collections.abc import Callable
from typing import Any

import httpx

from app.config import token_cardtrader

URL_BASE = "https://api.cardtrader.com/api/v2"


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
    ):
        self._token = token if token is not None else token_cardtrader()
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
