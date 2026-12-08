"""Cache LRU simples de respostas de busca (R$ 0, in-process)."""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from typing import Any


def cache_enabled() -> bool:
    return os.getenv("OFICIO_QUERY_CACHE", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


class _TTLCache:
    def __init__(self, maxsize: int = 64, ttl_s: float = 300.0) -> None:
        self.maxsize = maxsize
        self.ttl_s = ttl_s
        self._data: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            item = self._data.get(key)
            if not item:
                return None
            expires, value = item
            if expires < now:
                self._data.pop(key, None)
                return None
            self._data.move_to_end(key)
            return value

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            self._data[key] = (now + self.ttl_s, value)
            self._data.move_to_end(key)
            while len(self._data) > self.maxsize:
                self._data.popitem(last=False)


_SEARCH_CACHE = _TTLCache(
    maxsize=int(os.getenv("OFICIO_QUERY_CACHE_SIZE", "64")),
    ttl_s=float(os.getenv("OFICIO_QUERY_CACHE_TTL_S", "300")),
)


def search_cache_key(
    query: str,
    *,
    limit: int,
    fast: bool,
    municipality: str | None,
    edition: int | None,
    year: str | None,
) -> str:
    return "|".join(
        [
            query.strip().lower(),
            str(limit),
            "1" if fast else "0",
            municipality or "",
            str(edition or ""),
            year or "",
        ]
    )


def cache_get(key: str) -> Any | None:
    if not cache_enabled():
        return None
    return _SEARCH_CACHE.get(key)


def cache_set(key: str, value: Any) -> None:
    if not cache_enabled():
        return
    _SEARCH_CACHE.set(key, value)
