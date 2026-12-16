"""Logs de uso da aplicação — base para PUV / MVP / PEDIDO (avaliação em 48h)."""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Cookie, Header, Request, Response
from pydantic import BaseModel, Field, field_validator

from backend.api.rate_limit import enforce_rate_limit
from backend.api.routes.feedback import (
    COOKIE_NAME,
    TESTER_DISPLAY_NAME,
    _is_tester_name,
    _normalize_client_id,
    _normalize_name,
    _set_cookie,
)
from backend.paths import DATA_DIR

router = APIRouter(prefix="/api/usage", tags=["usage"])

_DB_PATH = DATA_DIR / "catalog" / "usage_events.sqlite"

# Eventos aceitos (evita lixo arbitrário no banco).
ALLOWED_EVENTS = frozenset(
    {
        "session_start",
        "search_submit",
        "search_result",
        "card_open",
        "pdf_view",
        "pdf_download",
        "feedback_open",
        "feedback_submit",
        "year_filter_change",
        "chat_submit",
        "chat_response",
        "chat_followup",
        "chat_reference_download",
        "chat_reference_view",
        "chat_new_thread",
        "chat_error",
    }
)


def _db_path() -> Path:
    path = _DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path()), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS usage_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id TEXT NOT NULL,
            display_name TEXT,
            is_test INTEGER NOT NULL DEFAULT 0,
            event_type TEXT NOT NULL,
            payload_json TEXT,
            path TEXT,
            created_at REAL NOT NULL,
            user_agent TEXT
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_usage_created ON usage_events(created_at)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_usage_client ON usage_events(client_id)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_usage_type ON usage_events(event_type)"
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_usage_test ON usage_events(is_test)"
    )
    conn.commit()
    return conn


def _resolve_client_id(body_id: str | None, cookie_id: str | None) -> str:
    return (
        _normalize_client_id(body_id)
        or _normalize_client_id(cookie_id)
        or uuid.uuid4().hex
    )


class UsageEventIn(BaseModel):
    event_type: str = Field(..., description="Tipo do evento de uso")
    client_id: str | None = None
    display_name: str | None = None
    is_test: bool | None = None
    payload: dict[str, Any] | None = None
    path: str | None = None

    @field_validator("event_type")
    @classmethod
    def known_event(cls, value: str) -> str:
        cleaned = str(value or "").strip()[:64]
        if cleaned not in ALLOWED_EVENTS:
            raise ValueError(f"event_type inválido: {cleaned}")
        return cleaned


class UsageBatchIn(BaseModel):
    events: list[UsageEventIn] = Field(default_factory=list, max_length=40)
    client_id: str | None = None
    display_name: str | None = None
    is_test: bool | None = None


class UsageAck(BaseModel):
    accepted: int
    client_id: str


class UsageSummary(BaseModel):
    total_events: int
    by_type: dict[str, int]
    unique_clients: int
    include_tests: bool
    since_hours: float | None = None


@router.post("/events", response_model=UsageAck)
def post_usage_events(
    request: Request,
    batch: UsageBatchIn,
    response: Response,
    oc_fb_id: str | None = Cookie(default=None, alias=COOKIE_NAME),
    user_agent: str | None = Header(default=None, alias="User-Agent"),
) -> UsageAck:
    """Recebe 1+ eventos do cliente (busca, PDF, feedback, etc.)."""
    enforce_rate_limit(request, "usage")
    cid = _resolve_client_id(batch.client_id, oc_fb_id)
    _set_cookie(response, cid)
    batch_name = _normalize_name(batch.display_name) if batch.display_name else ""
    now = time.time()
    accepted = 0
    with _connect() as conn:
        for item in batch.events:
            name = _normalize_name(item.display_name) if item.display_name else batch_name
            name = name or None
            is_test = 1 if (
                item.is_test
                or batch.is_test
                or _is_tester_name(name)
            ) else 0
            payload = item.payload or {}
            # Limita tamanho do JSON persistido.
            raw = json.dumps(payload, ensure_ascii=False)[:4000]
            conn.execute(
                """
                INSERT INTO usage_events
                    (client_id, display_name, is_test, event_type, payload_json,
                     path, created_at, user_agent)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    name,
                    is_test,
                    item.event_type,
                    raw,
                    (item.path or "")[:240] or None,
                    now,
                    (user_agent or "")[:240],
                ),
            )
            accepted += 1
        conn.commit()
    return UsageAck(accepted=accepted, client_id=cid)


@router.get("/summary", response_model=UsageSummary)
def usage_summary(
    include_tests: bool = False,
    since_hours: float | None = 48,
) -> UsageSummary:
    """Resumo para o quadro PUV/MVP/PEDIDO (janela padrão 48h)."""
    test_filter = "" if include_tests else " AND COALESCE(is_test, 0) = 0"
    time_filter = ""
    params: list[Any] = []
    if since_hours is not None and since_hours > 0:
        time_filter = " AND created_at >= ?"
        params.append(time.time() - since_hours * 3600)
    with _connect() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) FROM usage_events WHERE 1=1{test_filter}{time_filter}",
                params,
            ).fetchone()[0]
        )
        clients = int(
            conn.execute(
                "SELECT COUNT(DISTINCT client_id) FROM usage_events "
                f"WHERE 1=1{test_filter}{time_filter}",
                params,
            ).fetchone()[0]
        )
        rows = conn.execute(
            "SELECT event_type, COUNT(*) AS n FROM usage_events "
            f"WHERE 1=1{test_filter}{time_filter} "
            "GROUP BY event_type ORDER BY n DESC",
            params,
        ).fetchall()
    by_type = {str(r["event_type"]): int(r["n"]) for r in rows}
    return UsageSummary(
        total_events=total,
        by_type=by_type,
        unique_clients=clients,
        include_tests=include_tests,
        since_hours=since_hours,
    )


@router.get("/tester-name")
def tester_name() -> dict[str, str]:
    """Expõe o nome padronizado de testes (UI / documentação)."""
    return {"display_name": TESTER_DISPLAY_NAME}
