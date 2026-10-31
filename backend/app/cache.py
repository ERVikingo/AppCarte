"""Cache e blocchi su Redis, con la memoria del processo quando Redis non c'è.

Se Redis non è raggiungibile l'app continua a funzionare, solo senza cache e senza blocco:
ogni errore di Redis viene registrato nel log e trattato come "valore non presente".
Dopo un errore Redis non si richiama per mezzo minuto: ogni tentativo può costare secondi.
"""

import json
import logging
import os
import threading
import time
import uuid
import zlib
from collections import OrderedDict
from collections.abc import Callable, Hashable, Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

import redis

log = logging.getLogger(__name__)

PREFISSO = "tcg"
PAUSA_DOPO_ERRORE = 30
MASSIMO_RISPOSTE_IN_MEMORIA = 1000
# I test lo spengono: una risposta tenuta in memoria non deve passare da una richiesta all'altra.
IN_MEMORIA = True


class CacheRedis:
    def __init__(self, client: redis.Redis, prefisso: str = PREFISSO):
        self._redis = client
        self._prefisso = prefisso
        self._ferma_fino_a = 0.0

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
        if time.monotonic() < self._ferma_fino_a:
            return None
        try:
            grezzo = self._redis.get(self._chiave(nome))
        except redis.RedisError as errore:
            log.warning("Redis non disponibile in lettura (%s): proseguo senza cache", errore)
            self._ferma_fino_a = time.monotonic() + PAUSA_DOPO_ERRORE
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
        if time.monotonic() < self._ferma_fino_a:
            return
        try:
            grezzo = zlib.compress(json.dumps(valore, separators=(",", ":")).encode("utf-8"))
            self._redis.set(self._chiave(nome), grezzo, ex=ttl_secondi)
        except redis.RedisError as errore:
            log.warning("Redis non disponibile in scrittura (%s): proseguo senza cache", errore)
            self._ferma_fino_a = time.monotonic() + PAUSA_DOPO_ERRORE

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


class CacheMemoria:
    """Le risposte delle API quando Redis non c'è, come sul piano gratuito di Render.

    Vale per il processo che le ha calcolate. Oltre il massimo escono le meno usate di recente.
    """

    def __init__(self, massimo: int = MASSIMO_RISPOSTE_IN_MEMORIA):
        self._massimo = massimo
        self._righe: OrderedDict[str, tuple[float, bytes]] = OrderedDict()
        self._lucchetto = threading.Lock()  # le API girano su più thread

    def leggi(self, nome: str) -> Any | None:
        with self._lucchetto:
            riga = self._righe.get(nome)
            if riga is None:
                return None
            if riga[0] <= time.monotonic():
                del self._righe[nome]
                return None
            self._righe.move_to_end(nome)
        return json.loads(zlib.decompress(riga[1]))

    def scrivi(self, nome: str, valore: Any, ttl_secondi: int) -> None:
        grezzo = zlib.compress(json.dumps(valore, separators=(",", ":")).encode("utf-8"))
        with self._lucchetto:
            self._righe[nome] = (time.monotonic() + ttl_secondi, grezzo)
            self._righe.move_to_end(nome)
            while len(self._righe) > self._massimo:
                self._righe.popitem(last=False)


Cache = CacheRedis | CacheMemoria


@lru_cache(maxsize=1)
def cache_predefinita() -> Cache | None:
    return CacheRedis.da_ambiente() or (CacheMemoria() if IN_MEMORIA else None)


def get_cache() -> Cache | None:
    """Dipendenza FastAPI: i test la sostituiscono con una cache in memoria (o con None)."""
    return cache_predefinita()


_ricordati: dict[Hashable, tuple[float, Any]] = {}


def ricorda(chiave: Hashable, ttl_secondi: int, calcola: Callable[[], Any]) -> Any:
    """Un dato che cambia di rado e serve a molte richieste, tenuto per qualche tempo in memoria."""
    if not IN_MEMORIA:
        return calcola()
    adesso = time.monotonic()
    riga = _ricordati.get(chiave)
    if riga is not None and riga[0] > adesso:
        return riga[1]
    valore = calcola()
    _ricordati[chiave] = (adesso + ttl_secondi, valore)
    return valore
