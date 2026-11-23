from fastapi.testclient import TestClient

from ria_app.main import app


def test_liveness_contract_and_no_claimed_readiness() -> None:
    with TestClient(app) as client:
        response = client.get("/health/live")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "service": "ria-app",
            "check": "process-liveness",
        }
        assert client.get("/health/ready").status_code == 404
        assert client.get("/api/v1/clients").status_code == 404
