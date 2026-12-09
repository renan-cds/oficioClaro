"""Pesquisa de adoção: 1 resposta por client_id + totais (+ nome/opinião)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.routes.feedback import TESTER_DISPLAY_NAME

CID_A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
CID_B = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
CID_T = "cccccccccccccccccccccccccccccccc"


@pytest.fixture()
def feedback_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import backend.api.routes.feedback as feedback_mod

    db = tmp_path / "adoption_feedback.sqlite"
    monkeypatch.setattr(feedback_mod, "_DB_PATH", db)
    return TestClient(app)


def test_feedback_submit_once_then_lock(feedback_client: TestClient) -> None:
    first = feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": True,
            "would_pay": False,
            "display_name": "Maria Silva",
            "opinion_text": "Ajudou a achar a portaria.",
            "client_id": CID_A,
        },
    )
    assert first.status_code == 200
    body = first.json()
    assert body["answered"] is True
    assert body["adopt_daily"] is True
    assert body["would_pay"] is False
    assert body["display_name"] == "Maria Silva"
    assert body["is_test"] is False

    status = feedback_client.get(
        "/api/feedback/status", params={"client_id": CID_A}
    )
    assert status.status_code == 200
    assert status.json()["answered"] is True
    # GET /status não devolve PII (nome/opinião).
    assert status.json().get("display_name") is None
    assert status.json().get("opinion_text") is None

    second = feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": False,
            "would_pay": True,
            "display_name": "Maria Silva",
            "client_id": CID_A,
        },
    )
    assert second.status_code == 409

    stats = feedback_client.get("/api/feedback/stats")
    assert stats.status_code == 200
    data = stats.json()
    assert data["total"] == 1
    assert data["adopt_daily_yes"] == 1
    assert data["would_pay_no"] == 1


def test_feedback_requires_name(feedback_client: TestClient) -> None:
    res = feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": True,
            "would_pay": True,
            "display_name": " ",
            "client_id": CID_B,
        },
    )
    assert res.status_code == 422


def test_tester_name_excluded_from_stats(feedback_client: TestClient) -> None:
    feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": True,
            "would_pay": True,
            "display_name": TESTER_DISPLAY_NAME,
            "client_id": CID_T,
        },
    )
    stats = feedback_client.get("/api/feedback/stats")
    assert stats.json()["total"] == 0
    with_tests = feedback_client.get(
        "/api/feedback/stats", params={"include_tests": True}
    )
    assert with_tests.json()["total"] == 1


def test_feedback_rejects_weak_client_id(feedback_client: TestClient) -> None:
    res = feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": True,
            "would_pay": False,
            "display_name": "Ana",
            "client_id": "short",
        },
    )
    # client_id fraco é ignorado; um UUID novo é gerado e a resposta grava.
    assert res.status_code == 200
    assert len(res.json()["client_id"]) == 32
