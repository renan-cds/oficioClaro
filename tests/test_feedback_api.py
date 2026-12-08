"""Pesquisa de adoção: 1 resposta por client_id + totais."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app


@pytest.fixture()
def feedback_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import backend.api.routes.feedback as feedback_mod

    db = tmp_path / "adoption_feedback.sqlite"
    monkeypatch.setattr(feedback_mod, "_DB_PATH", db)
    return TestClient(app)


def test_feedback_submit_once_then_lock(feedback_client: TestClient) -> None:
    client_id = "testclientabcdef0123456789"
    first = feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": True,
            "would_pay": False,
            "client_id": client_id,
        },
    )
    assert first.status_code == 200
    body = first.json()
    assert body["answered"] is True
    assert body["adopt_daily"] is True
    assert body["would_pay"] is False

    status = feedback_client.get(
        "/api/feedback/status", params={"client_id": client_id}
    )
    assert status.status_code == 200
    assert status.json()["answered"] is True

    second = feedback_client.post(
        "/api/feedback",
        json={
            "adopt_daily": False,
            "would_pay": True,
            "client_id": client_id,
        },
    )
    assert second.status_code == 409

    stats = feedback_client.get("/api/feedback/stats")
    assert stats.status_code == 200
    data = stats.json()
    assert data["total"] == 1
    assert data["adopt_daily_yes"] == 1
    assert data["would_pay_no"] == 1
