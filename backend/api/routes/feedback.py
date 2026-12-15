"""Pesquisa de adoção / disposição a pagar (1 resposta por visitante).

Inclui nome (obrigatório no cliente, persistido no browser) e opinião opcional.
Respostas de tester padronizado (TESTE OficioClaro) ficam marcadas is_test=1
para não misturar com métricas reais.
"""

from __future__ import annotations

import os
import re
import sqlite3
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Cookie, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from backend.api.rate_limit import enforce_rate_limit
from backend.paths import DATA_DIR

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

COOKIE_NAME = "oc_fb_id"
_DB_PATH = DATA_DIR / "catalog" / "adoption_feedback.sqlite"
# UUID hex (32) ou UUID canônico; evita IDs curtos adivinháveis.
_CLIENT_ID_RE = re.compile(
    r"^(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$",
    re.IGNORECASE,
)

# Nome padronizado do usuário de testes — nunca entra nos totais “reais”.
TESTER_DISPLAY_NAME = "TESTE OficioClaro"


def _db_path() -> Path:
    path = _DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _is_tester_name(name: str | None) -> bool:
    if not name:
        return False
    return name.strip().casefold() == TESTER_DISPLAY_NAME.casefold()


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
            user_agent TEXT,
            display_name TEXT,
            opinion_text TEXT,
            is_test INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    cols = {row[1] for row in conn.execute("PRAGMA table_info(adoption_feedback)")}
    migrations = {
        "display_name": "ALTER TABLE adoption_feedback ADD COLUMN display_name TEXT",
        "opinion_text": "ALTER TABLE adoption_feedback ADD COLUMN opinion_text TEXT",
        "is_test": (
            "ALTER TABLE adoption_feedback ADD COLUMN is_test INTEGER NOT NULL DEFAULT 0"
        ),
    }
    for col, sql in migrations.items():
        if col not in cols:
            conn.execute(sql)
    conn.commit()
    return conn


def _normalize_client_id(raw: str | None) -> str | None:
    if not raw:
        return None
    value = str(raw).strip()[:64]
    if not _CLIENT_ID_RE.fullmatch(value):
        return None
    return value.lower().replace("-", "")


def _normalize_name(raw: str | None) -> str:
    value = " ".join(str(raw or "").split()).strip()
    return value[:80]


def _normalize_opinion(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = str(raw).strip()
    if not value:
        return None
    return value[:2000]


class FeedbackSubmit(BaseModel):
    adopt_daily: bool = Field(..., description="Usaria no dia a dia de trabalho?")
    would_pay: bool = Field(..., description="Pagaria para utilizar?")
    display_name: str = Field(..., description="Nome da pessoa (obrigatório)")
    opinion_text: str | None = Field(
        None, description="Comentário livre opcional sobre a experiência"
    )
    client_id: str | None = Field(
        None, description="ID estável do navegador (localStorage)"
    )
    is_test: bool | None = Field(
        None, description="Força marcar como tester (além do nome padronizado)"
    )

    @field_validator("display_name")
    @classmethod
    def name_required(cls, value: str) -> str:
        cleaned = _normalize_name(value)
        if len(cleaned) < 2:
            raise ValueError("Informe seu nome (mínimo 2 caracteres).")
        return cleaned


class FeedbackStatus(BaseModel):
    answered: bool
    client_id: str
    adopt_daily: bool | None = None
    would_pay: bool | None = None
    # PII só no POST de submit (eco ao autor). GET /status não devolve nome/opinião.
    display_name: str | None = None
    opinion_text: str | None = None
    is_test: bool | None = None


class FeedbackStats(BaseModel):
    total: int
    adopt_daily_yes: int
    adopt_daily_no: int
    would_pay_yes: int
    would_pay_no: int
    include_tests: bool = False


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


def _cookie_secure() -> bool:
    if os.getenv("OFICIO_COOKIE_SECURE", "").strip().lower() in ("1", "true", "yes"):
        return True
    if os.getenv("OFICIO_COOKIE_SECURE", "").strip().lower() in ("0", "false", "no"):
        return False
    # Fly / Render (HTTPS em produção).
    return bool(
        (os.getenv("FLY_APP_NAME") or "").strip()
        or (os.getenv("RENDER") or "").strip()
    )


def _set_cookie(response: Response, client_id: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=client_id,
        max_age=60 * 60 * 24 * 400,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(),
        path="/",
    )


def _row_to_status(
    cid: str,
    row: sqlite3.Row | None,
    *,
    include_pii: bool = False,
) -> FeedbackStatus:
    if not row:
        return FeedbackStatus(answered=False, client_id=cid)
    keys = row.keys()
    return FeedbackStatus(
        answered=True,
        client_id=cid,
        adopt_daily=bool(row["adopt_daily"]),
        would_pay=bool(row["would_pay"]),
        display_name=(
            (row["display_name"] if "display_name" in keys else None)
            if include_pii
            else None
        ),
        opinion_text=(
            (row["opinion_text"] if "opinion_text" in keys else None)
            if include_pii
            else None
        ),
        is_test=bool(row["is_test"]) if "is_test" in keys else False,
    )


@router.get("/status", response_model=FeedbackStatus)
def feedback_status(
    request: Request,
    response: Response,
    client_id: str | None = None,
    oc_fb_id: str | None = Cookie(default=None, alias=COOKIE_NAME),
) -> FeedbackStatus:
    enforce_rate_limit(request, "feedback")
    # Preferir cookie HttpOnly; query client_id só se coincidir / sem cookie.
    cookie_cid = _normalize_client_id(oc_fb_id)
    query_cid = _normalize_client_id(client_id)
    if cookie_cid and query_cid and cookie_cid != query_cid:
        # Não deixa um client_id de query sobrescrever o cookie (IDOR).
        cid = cookie_cid
    else:
        cid = cookie_cid or query_cid or uuid.uuid4().hex
    _set_cookie(response, cid)
    with _connect() as conn:
        row = _lookup(conn, cid)
    # Status público: sem nome/opinião (PII).
    return _row_to_status(cid, row, include_pii=False)


@router.post("", response_model=FeedbackStatus)
def submit_feedback(
    request: Request,
    payload: FeedbackSubmit,
    response: Response,
    oc_fb_id: str | None = Cookie(default=None, alias=COOKIE_NAME),
    user_agent: str | None = Header(default=None, alias="User-Agent"),
) -> FeedbackStatus:
    enforce_rate_limit(request, "feedback")
    cid = _resolve_client_id(payload.client_id, oc_fb_id)
    _set_cookie(response, cid)
    name = _normalize_name(payload.display_name)
    opinion = _normalize_opinion(payload.opinion_text)
    is_test = 1 if (payload.is_test or _is_tester_name(name)) else 0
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
                (client_id, adopt_daily, would_pay, created_at, user_agent,
                 display_name, opinion_text, is_test)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                cid,
                1 if payload.adopt_daily else 0,
                1 if payload.would_pay else 0,
                time.time(),
                (user_agent or "")[:240],
                name,
                opinion,
                is_test,
            ),
        )
        conn.commit()
    return FeedbackStatus(
        answered=True,
        client_id=cid,
        adopt_daily=payload.adopt_daily,
        would_pay=payload.would_pay,
        display_name=name,
        opinion_text=opinion,
        is_test=bool(is_test),
    )


@router.get("/stats", response_model=FeedbackStats)
def feedback_stats(include_tests: bool = False) -> FeedbackStats:
    """Totais agregados — por padrão exclui respostas de tester."""
    test_filter = "" if include_tests else " AND COALESCE(is_test, 0) = 0"
    with _connect() as conn:
        total = int(
            conn.execute(
                f"SELECT COUNT(*) FROM adoption_feedback WHERE 1=1{test_filter}"
            ).fetchone()[0]
        )
        adopt_yes = int(
            conn.execute(
                "SELECT COUNT(*) FROM adoption_feedback "
                f"WHERE adopt_daily = 1{test_filter}"
            ).fetchone()[0]
        )
        pay_yes = int(
            conn.execute(
                "SELECT COUNT(*) FROM adoption_feedback "
                f"WHERE would_pay = 1{test_filter}"
            ).fetchone()[0]
        )
    return FeedbackStats(
        total=total,
        adopt_daily_yes=adopt_yes,
        adopt_daily_no=max(0, total - adopt_yes),
        would_pay_yes=pay_yes,
        would_pay_no=max(0, total - pay_yes),
        include_tests=include_tests,
    )
