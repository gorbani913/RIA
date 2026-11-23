from fastapi.testclient import TestClient

from ria_pipeline.main import app


def test_liveness_is_explicit_and_exposes_no_database_details() -> None:
    with TestClient(app) as client:
        response = client.get("/health/live")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "service": "ria-pipeline",
            "check": "process-liveness",
        }
        assert client.get("/health/ready").status_code == 404


def test_no_business_routes_are_published() -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/securities").status_code == 404
