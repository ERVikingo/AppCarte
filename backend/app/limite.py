"""Limite ai tentativi (accesso, recupero password), contro chi prova password a raffica.

I conteggi stanno su Redis se c'è, così valgono per tutti i processi del backend e sopravvivono
ai riavvii; senza Redis (o se non risponde) si usa la memoria del processo, meglio di niente.
"""

import logging
import os
import time
from functools import lru_cache
from typing import Protocol

import redis

log = logging.getLogger(__name__)


class Contatori(Protocol):
    def conta(self, chiave: str) -> tuple[int, int]:
        """(tentativi, secondi alla scadenza) della finestra in corso; (0, 0) se non ce n'è."""
        ...

    def aggiungi(self, chiave: str, finestra: int) -> None:
        """Conta un tentativo. La finestra parte dal primo e non si allunga."""
        ...

    def azzera(self, chiave: str) -> None: ...


class ContatoriInMemoria:
    def __init__(self) -> None:
        self._dati: dict[str, tuple[int, float]] = {}

    def conta(self, chiave: str) -> tuple[int, int]:
        n, scade = self._dati.get(chiave, (0, 0.0))
        resta = scade - time.monotonic()
        if resta <= 0:
            self._dati.pop(chiave, None)
            return 0, 0
        return n, int(resta) + 1

    def aggiungi(self, chiave: str, finestra: int) -> None:
        n, _ = self.conta(chiave)
        scade = self._dati[chiave][1] if n else time.monotonic() + finestra
        self._dati[chiave] = (n + 1, scade)

    def azzera(self, chiave: str) -> None:
        self._dati.pop(chiave, None)


class ContatoriRedis:
    def __init__(self, client: redis.Redis, ripiego: Contatori) -> None:
        self._redis = client
        self._ripiego = ripiego

    def _k(self, chiave: str) -> str:
        return f"tcg:limite:{chiave}"

    def conta(self, chiave: str) -> tuple[int, int]:
        try:
            pipe = self._redis.pipeline()
            pipe.get(self._k(chiave))
            pipe.ttl(self._k(chiave))
            n, ttl = pipe.execute()
            return (int(n), max(int(ttl), 1)) if n is not None else (0, 0)
        except redis.RedisError as errore:
            log.warning("Redis non disponibile per il limite tentativi (%s)", errore)
            return self._ripiego.conta(chiave)

    def aggiungi(self, chiave: str, finestra: int) -> None:
        try:
            pipe = self._redis.pipeline()
            pipe.set(self._k(chiave), 0, ex=finestra, nx=True)
            pipe.incr(self._k(chiave))
            pipe.execute()
        except redis.RedisError as errore:
            log.warning("Redis non disponibile per il limite tentativi (%s)", errore)
            self._ripiego.aggiungi(chiave, finestra)

    def azzera(self, chiave: str) -> None:
        try:
            self._redis.delete(self._k(chiave))
        except redis.RedisError:
            pass
        self._ripiego.azzera(chiave)


_MEMORIA = ContatoriInMemoria()


@lru_cache(maxsize=1)
def contatori_predefiniti() -> Contatori:
    url = os.environ.get("REDIS_URL", "").strip()
    if not url:
        return _MEMORIA
    return ContatoriRedis(
        redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2), _MEMORIA
    )


def get_contatori() -> Contatori:
    """Dipendenza FastAPI: i test la sostituiscono con contatori in memoria nuovi."""
    return contatori_predefiniti()


def secondi_di_attesa(contatori: Contatori, regole: list[tuple[str, int]]) -> int:
    """Se una delle regole (chiave, massimo) è superata, quanti secondi aspettare; altrimenti 0."""
    attesa = 0
    for chiave, massimo in regole:
        n, resta = contatori.conta(chiave)
        if n >= massimo:
            attesa = max(attesa, resta)
    return attesa
