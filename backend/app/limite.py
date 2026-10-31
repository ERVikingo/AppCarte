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
from fastapi import Depends, HTTPException, Request, status

log = logging.getLogger(__name__)

# Limite alle richieste (non ai tentativi di accesso): una finestra di un minuto.
FINESTRA_RICHIESTE = 60
# Il catalogo è pubblico: per IP. Le API private: per utente, così uno non blocca un altro.
MAX_RICHIESTE_CATALOGO_IP = 240
MAX_RICHIESTE_UTENTE = 300
# Dopo un errore Redis non si richiama per mezzo minuto: ogni tentativo può costare secondi.
PAUSA_DOPO_ERRORE = 30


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
        self._ferma_fino_a = 0.0

    def _fermo(self) -> bool:
        return time.monotonic() < self._ferma_fino_a

    def _k(self, chiave: str) -> str:
        return f"tcg:limite:{chiave}"

    def conta(self, chiave: str) -> tuple[int, int]:
        if self._fermo():
            return self._ripiego.conta(chiave)
        try:
            pipe = self._redis.pipeline()
            pipe.get(self._k(chiave))
            pipe.ttl(self._k(chiave))
            n, ttl = pipe.execute()
            return (int(n), max(int(ttl), 1)) if n is not None else (0, 0)
        except redis.RedisError as errore:
            log.warning("Redis non disponibile per il limite tentativi (%s)", errore)
            self._ferma_fino_a = time.monotonic() + PAUSA_DOPO_ERRORE
            return self._ripiego.conta(chiave)

    def aggiungi(self, chiave: str, finestra: int) -> None:
        if self._fermo():
            self._ripiego.aggiungi(chiave, finestra)
            return
        try:
            pipe = self._redis.pipeline()
            pipe.set(self._k(chiave), 0, ex=finestra, nx=True)
            pipe.incr(self._k(chiave))
            pipe.execute()
        except redis.RedisError as errore:
            log.warning("Redis non disponibile per il limite tentativi (%s)", errore)
            self._ferma_fino_a = time.monotonic() + PAUSA_DOPO_ERRORE
            self._ripiego.aggiungi(chiave, finestra)

    def azzera(self, chiave: str) -> None:
        if self._fermo():
            self._ripiego.azzera(chiave)
            return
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


def conta_richiesta(contatori: Contatori, chiave: str, massimo: int) -> int:
    """Conta una richiesta nella finestra di un minuto, se il limite non è già superato.

    Restituisce quanti secondi aspettare (0 se la richiesta passa). Le richieste respinte non
    si contano, così chi insiste non allunga da solo il blocco.
    """
    attesa = secondi_di_attesa(contatori, [(chiave, massimo)])
    if not attesa:
        contatori.aggiungi(chiave, FINESTRA_RICHIESTE)
    return attesa


def risposta_troppe_richieste(attesa: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Troppe richieste. Riprova tra {attesa} secondi.",
        headers={"Retry-After": str(attesa)},
    )


def limite_catalogo(richiesta: Request, contatori: Contatori = Depends(get_contatori)) -> None:
    """Dipendenza delle API del catalogo: limite per IP."""
    # Dietro un proxy andrebbe letto l'IP inoltrato: vedi il commento su _ip in api/accesso.py.
    ip = richiesta.client.host if richiesta.client else "sconosciuto"
    attesa = conta_richiesta(contatori, f"richieste:catalogo:ip:{ip}", MAX_RICHIESTE_CATALOGO_IP)
    if attesa:
        raise risposta_troppe_richieste(attesa)


def limite_utente(contatori: Contatori, utente_id: int) -> None:
    """Limite delle API private: per utente loggato."""
    attesa = conta_richiesta(contatori, f"richieste:utente:{utente_id}", MAX_RICHIESTE_UTENTE)
    if attesa:
        raise risposta_troppe_richieste(attesa)
