from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.exceptions import NotFoundError
from app.main import create_app


def test_not_found_returns_structured_error(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert "X-Request-ID" in response.headers
    payload = response.json()
    assert payload["error"]["code"] == "not_found"
    assert payload["error"]["request_id"] == response.headers["X-Request-ID"]


def test_custom_app_exception_and_validation_error() -> None:
    app = create_app()

    class SamplePayload(BaseModel):
        count: int

    @app.get("/api/v1/_test/not-found")
    def trigger_not_found() -> None:
        raise NotFoundError("Paper was not found.", details={"paper_id": "abc"})

    @app.post("/api/v1/_test/validate")
    def trigger_validation(body: SamplePayload) -> SamplePayload:
        return body

    with TestClient(app) as client:
        not_found_res = client.get(
            "/api/v1/_test/not-found", headers={"X-Request-ID": "req-123"}
        )
        validation_res = client.post("/api/v1/_test/validate", json={"count": "bad"})

    assert not_found_res.status_code == 404
    assert not_found_res.json() == {
        "error": {
            "code": "not_found",
            "message": "Paper was not found.",
            "details": {"paper_id": "abc"},
            "request_id": "req-123",
        }
    }

    assert validation_res.status_code == 422
    validation_payload = validation_res.json()
    assert validation_payload["error"]["code"] == "validation_error"
    assert isinstance(validation_payload["error"]["details"], list)


def test_cors_allows_configured_origin(client: TestClient) -> None:
    response = client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
