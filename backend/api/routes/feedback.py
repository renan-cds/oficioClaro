"""Pesquisa de adoção / disposição a pagar (1 resposta por visitante)."""

from __future__ import annotations

import sqlite3
import time
import uuid
from pathlib import Path
from fastapi import APIRouter, Cookie, Header, HTTPException, Response
from pydantic import BaseModel, Field

from backend.paths import DATA_DIR

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

COOKIE_NAME = "oc_fb_id"
_DB_PATH = DATA_DIR / "catalog" / "adoption_feedback.sqlite"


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
        CREATE TABLE IF NOT EXISTS adoption_feedback (
            client_id TEXT PRIMARY KEY,
            adopt_daily INTEGER NOT NULL,
            would_pay INTEGER NOT NULL,
            created_at REAL NOT NULL,
            user_agent TEXT
        )
        """
    )
    conn.commit()
    return conn


def _normalize_client_id(raw: str | None) -> str | None:
    if not raw:
        return None
    value = str(raw).strip()[:64]
    if len(value) < 8:
        return None
    return value


class FeedbackSubmit(BaseModel):
    adopt_daily: bool = Field(..., description="Usaria no dia a dia de trabalho?")
    would_pay: bool = Field(..., description="Pagaria para utilizar?")
    client_id: str | None = Field(
        None, description="ID estável do navegador (localStorage)"
    )


class FeedbackStatus(BaseModel):
    answered: bool
    client_id: str
    adopt_daily: bool | None = None
    would_pay: bool | None = None


class FeedbackStats(BaseModel):
    total: int
    adopt_daily_yes: int
    adopt_daily_no: int
    would_pay_yes: int
    would_pay_no: int


def _lookup(conn: sqlite3.Connection, client_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM adoption_feedback WHERE client_id = ?",
        (client_id,),
    ).fetchone()


def _resolve_client_id(
    body_id: str | None,
    cookie_id: str | None,
) -> str:
    return (
        _normalize_client_id(body_id)
        or _normalize_client_id(cookie_id)
        or uuid.uuid4().hex
    )


def _set_cookie(response: Response, client_id: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=client_id,
        max_age=60 * 60 * 24 * 400,
        httponly=True,
        samesite="lax",
        secure=False,
        path="/",
    )


@router.get("/status", response_model=FeedbackStatus)
def feedback_status(
    response: Response,
    client_id: str | None = None,
    oc_fb_id: str | None = Cookie(default=None, alias=COOKIE_NAME),
) -> FeedbackStatus:
    cid = _resolve_client_id(client_id, oc_fb_id)
    _set_cookie(response, cid)
    with _connect() as conn:
        row = _lookup(conn, cid)
    if not row:
        return FeedbackStatus(answered=False, client_id=cid)
    return FeedbackStatus(
        answered=True,
        client_id=cid,
        adopt_daily=bool(row["adopt_daily"]),
        would_pay=bool(row["would_pay"]),
    )


@router.post("", response_model=FeedbackStatus)
def submit_feedback(
    payload: FeedbackSubmit,
    response: Response,
    oc_fb_id: str | None = Cookie(default=None, alias=COOKIE_NAME),
    user_agent: str | None = Header(default=None, alias="User-Agent"),
) -> FeedbackStatus:
    cid = _resolve_client_id(payload.client_id, oc_fb_id)
    _set_cookie(response, cid)
    with _connect() as conn:
        existing = _lookup(conn, cid)
        if existing:
            raise HTTPException(
                status_code=409,
                detail="Você já respondeu esta pesquisa.",
            )
        conn.execute(
            """
            INSERT INTO adoption_feedback
                (client_id, adopt_daily, would_pay, created_at, user_agent)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                cid,
                1 if payload.adopt_daily else 0,
                1 if payload.would_pay else 0,
                time.time(),
                (user_agent or "")[:240],
            ),
        )
        conn.commit()
    return FeedbackStatus(
        answered=True,
        client_id=cid,
        adopt_daily=payload.adopt_daily,
        would_pay=payload.would_pay,
    )


@router.get("/stats", response_model=FeedbackStats)
def feedback_stats() -> FeedbackStats:
    """Totais agregados (sem identificação) — útil para validação acadêmica."""
    with _connect() as conn:
        total = int(
            conn.execute("SELECT COUNT(*) FROM adoption_feedback").fetchone()[0]
        )
        adopt_yes = int(
            conn.execute(
                "SELECT COUNT(*) FROM adoption_feedback WHERE adopt_daily = 1"
            ).fetchone()[0]
        )
        pay_yes = int(
            conn.execute(
                "SELECT COUNT(*) FROM adoption_feedback WHERE would_pay = 1"
            ).fetchone()[0]
        )
    return FeedbackStats(
        total=total,
        adopt_daily_yes=adopt_yes,
        adopt_daily_no=max(0, total - adopt_yes),
        would_pay_yes=pay_yes,
        would_pay_no=max(0, total - pay_yes),
    )
