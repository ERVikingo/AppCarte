"""Cache e blocchi su Redis.

Se Redis non è raggiungibile l'app continua a funzionare, solo senza cache e senza blocco:
ogni errore di Redis viene registrato nel log e trattato come "valore non presente".
"""

import json
import logging
import os
import uuid
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

import redis

log = logging.getLogger(__name__)

PREFISSO = "tcg"


class CacheRedis:
    def __init__(self, client: redis.Redis, prefisso: str = PREFISSO):
        self._redis = client
        self._prefisso = prefisso

    @classmethod
    def da_ambiente(cls) -> "CacheRedis | None":
        """Crea la cache da REDIS_URL. Restituisce None se la variabile non è impostata."""
        url = os.environ.get("REDIS_URL", "").strip()
        if not url:
            return None
        return cls(redis.Redis.from_url(url, socket_connect_timeout=3, socket_timeout=10))

    def _chiave(self, nome: str) -> str:
        return f"{self._prefisso}:{nome}"

    def leggi(self, nome: str) -> Any | None:
        """Il valore salvato, oppure None se manca, è scaduto o Redis non risponde."""
        try:
            grezzo = self._redis.get(self._chiave(nome))
        except redis.RedisError as errore:
            log.warning("Redis non disponibile in lettura (%s): proseguo senza cache", errore)
            return None
        if grezzo is None:
            return None
        try:
            return json.loads(zlib.decompress(grezzo))
        except (zlib.error, ValueError):
            log.warning("Valore in cache illeggibile per %s: lo ignoro", nome)
            return None

    def scrivi(self, nome: str, valore: Any, ttl_secondi: int) -> None:
        """Salva un valore (JSON compresso) che scade dopo `ttl_secondi`."""
        try:
            grezzo = zlib.compress(json.dumps(valore, separators=(",", ":")).encode("utf-8"))
            self._redis.set(self._chiave(nome), grezzo, ex=ttl_secondi)
        except redis.RedisError as errore:
            log.warning("Redis non disponibile in scrittura (%s): proseguo senza cache", errore)

    @contextmanager
    def blocco(self, nome: str, durata_massima: int) -> Iterator[bool]:
        """Blocco esclusivo: dà True a chi lo ottiene e False a chi lo trova già preso.

        Il blocco scade da solo dopo `durata_massima` secondi, così un processo morto non lo
        tiene occupato per sempre. Se Redis non risponde, dà True (meglio girare che fermarsi).
        """
        chiave = self._chiave(f"blocco:{nome}")
        mio = uuid.uuid4().hex
        try:
            ottenuto = bool(self._redis.set(chiave, mio, nx=True, ex=durata_massima))
        except redis.RedisError as errore:
            log.warning("Redis non disponibile per il blocco '%s' (%s): proseguo", nome, errore)
            yield True
            return
        try:
            yield ottenuto
        finally:
            if ottenuto:
                try:
                    # Lo rilasciamo solo se è ancora nostro (non scaduto e ripreso da altri).
                    if self._redis.get(chiave) == mio.encode():
                        self._redis.delete(chiave)
                except redis.RedisError:
                    pass


@lru_cache(maxsize=1)
def cache_predefinita() -> CacheRedis | None:
    return CacheRedis.da_ambiente()


def get_cache() -> CacheRedis | None:
    """Dipendenza FastAPI: i test la sostituiscono con una cache in memoria (o con None)."""
    return cache_predefinita()
