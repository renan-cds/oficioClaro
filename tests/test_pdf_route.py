from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.api.main import app
from backend.paths import RAW_DIR

pytestmark = pytest.mark.skipif(
    not (RAW_DIR / "dom_20170314_2803.pdf").exists(),
    reason="PDF golden ausente em data/raw",
)


def test_api_pdf_serves_local_mirror() -> None:
    client = TestClient(app)
    response = client.get("/api/pdf/dom_20170314_2803")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content[:4] == b"%PDF"


def test_api_pdf_unknown_returns_official_hint() -> None:
    client = TestClient(app)
    response = client.get("/api/pdf/dom_20990101_0001")
    assert response.status_code == 404