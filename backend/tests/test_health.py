from fastapi.testclient import TestClient

from ragger.main import app


def test_health_reports_liveness_without_exposing_secrets(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "synthetic-provider-key")
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "synthetic-provider-key" not in response.text
