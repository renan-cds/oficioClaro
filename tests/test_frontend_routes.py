from fastapi.testclient import TestClient

from backend.api.main import app


def test_mobile_redirects_to_home() -> None:
    client = TestClient(app, follow_redirects=False)
    response = client.get("/mobile")
    assert response.status_code == 302
    assert response.headers.get("location") == "/"