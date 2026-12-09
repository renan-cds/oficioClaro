"""Logs de uso para métricas PUV/MVP/PEDIDO."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.api.routes.feedback import TESTER_DISPLAY_NAME


@pytest.fixture()
def usage_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import backend.api.routes.usage as usage_mod

    db = tmp_path / "usage_events.sqlite"
    monkeypatch.setattr(usage_mod, "_DB_PATH", db)
    return TestClient(app)


def test_usage_events_batch_and_summary(usage_client: TestClient) -> None:
    res = usage_client.post(
        "/api/usage/events",
        json={
            "client_id": "usageclientabcdef01234567",
            "display_name": "João Real",
            "events": [
                {"event_type": "session_start", "payload": {}},
                {
                    "event_type": "search_submit",
                    "payload": {"query": "Higino Diego"},
                },
                {
                    "event_type": "search_result",
                    "payload": {"result_count": 3, "status": "ambiguous"},
                },
                {
                    "event_type": "pdf_view",
                    "payload": {"document_id": "dom_x", "in_app": True},
                },
            ],
        },
    )
    assert res.status_code == 200
    assert res.json()["accepted"] == 4

    summary = usage_client.get(
        "/api/usage/summary", params={"since_hours": 48, "include_tests": False}
    )
    assert summary.status_code == 200
    data = summary.json()
    assert data["total_events"] == 4
    assert data["unique_clients"] == 1
    assert data["by_type"]["search_submit"] == 1
    assert data["by_type"]["pdf_view"] == 1


def test_usage_tester_excluded_by_default(usage_client: TestClient) -> None:
    usage_client.post(
        "/api/usage/events",
        json={
            "client_id": "usageclienttester00000001",
            "display_name": TESTER_DISPLAY_NAME,
            "events": [{"event_type": "session_start", "payload": {}}],
        },
    )
    real = usage_client.get("/api/usage/summary", params={"since_hours": 48})
    assert real.json()["total_events"] == 0
    with_tests = usage_client.get(
        "/api/usage/summary",
        params={"since_hours": 48, "include_tests": True},
    )
    assert with_tests.json()["total_events"] == 1


def test_usage_rejects_unknown_event(usage_client: TestClient) -> None:
    res = usage_client.post(
        "/api/usage/events",
        json={
            "client_id": "usageclientbad00000000001",
            "events": [{"event_type": "hack_the_planet", "payload": {}}],
        },
    )
    assert res.status_code == 422


def test_tester_name_endpoint(usage_client: TestClient) -> None:
    res = usage_client.get("/api/usage/tester-name")
    assert res.status_code == 200
    assert res.json()["display_name"] == TESTER_DISPLAY_NAME
