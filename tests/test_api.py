from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def client() -> TestClient:
    return TestClient(create_app(Settings()))


def test_health_is_live() -> None:
    response = client().get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_application_ready() -> None:
    response = client().get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_ready_when_application_not_ready() -> None:
    test_client = client()
    test_client.app.state.ready = False
    response = test_client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "not_ready"}


def test_request_id_is_preserved_and_invalid_id_replaced() -> None:
    test_client = client()
    provided = "7eb88157-a7a4-4e5c-a5b9-512ce08127d6"
    assert (
        test_client.get("/health", headers={"X-Request-ID": provided}).headers[
            "X-Request-ID"
        ]
        == provided
    )
    assert (
        test_client.get("/health", headers={"X-Request-ID": "invalid"}).headers[
            "X-Request-ID"
        ]
        != "invalid"
    )
