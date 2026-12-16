"""Rate limit simples em memória (por IP + rota) — protege Groq/CPU."""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_LOCK = threading.Lock()
_HITS: dict[str, deque[float]] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _limit_for(bucket: str) -> tuple[int, float]:
    """Retorna (max_hits, window_seconds)."""
    defaults = {
        "search": (30, 60.0),
        "chat": (20, 60.0),
        "pdf_download": (30, 60.0),
        "summary": (20, 60.0),
        "document_qa": (12, 60.0),
        "locate": (40, 60.0),
        "feedback": (15, 60.0),
        "usage": (60, 60.0),
        "default": (60, 60.0),
    }
    max_hits, window = defaults.get(bucket, defaults["default"])
    env_hits = os.getenv(f"OFICIO_RL_{bucket.upper()}_MAX", "").strip()
    env_win = os.getenv(f"OFICIO_RL_{bucket.upper()}_WINDOW", "").strip()
    if env_hits.isdigit():
        max_hits = max(1, int(env_hits))
    if env_win:
        try:
            window = max(1.0, float(env_win))
        except ValueError:
            pass
    return max_hits, window


def rate_limit_enabled() -> bool:
    return os.getenv("OFICIO_RATE_LIMIT", "1").strip().lower() not in (
        "0",
        "false",
        "no",
    )


def enforce_rate_limit(request: Request, bucket: str = "default") -> None:
    if not rate_limit_enabled():
        return
    max_hits, window = _limit_for(bucket)
    key = f"{bucket}:{_client_ip(request)}"
    now = time.monotonic()
    with _LOCK:
        q = _HITS[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= max_hits:
            raise HTTPException(
                status_code=429,
                detail="Muitas requisições. Aguarde um momento e tente de novo.",
            )
        q.append(now)
