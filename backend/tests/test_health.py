from fastapi.testclient import TestClient


def test_health_endpoint_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["service"] == "twiggy-genie-api"
    assert "environment" in body
    assert "version" in body


def test_health_endpoint_db_failure(client: TestClient, monkeypatch) -> None:
    import app.api.health as health_mod

    monkeypatch.setattr(health_mod, "check_db_connection", lambda _db: (False, "connection refused"))
    response = client.get("/api/health")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["database"] == "disconnected"
    assert body["database_error"] == "connection refused"
