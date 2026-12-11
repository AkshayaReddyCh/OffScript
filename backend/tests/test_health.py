from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app, create_app

client = TestClient(app)


def test_root_endpoint() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "Offscript API",
        "version": "1.0.0",
        "docs": "/docs",
    }


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "service": "Offscript API",
        "version": "1.0.0",
    }


def test_docs_available() -> None:
    docs_response = client.get("/docs")
    schema_response = client.get("/openapi.json")

    assert docs_response.status_code == 200
    assert schema_response.status_code == 200
    schema = schema_response.json()
    assert schema["info"]["title"] == "Offscript API"
    assert schema["info"]["description"] == "Backend services for Offscript"
    assert schema["info"]["version"] == "1.0.0"


def test_not_found_returns_consistent_error_shape() -> None:
    response = client.get("/nonexistent-route")

    assert response.status_code == 404
    assert response.json() == {
        "status": "error",
        "detail": "Not Found",
    }


def test_unhandled_exception_does_not_leak_internal_details() -> None:
    test_app = create_app()

    @test_app.get("/_boom")
    def boom() -> None:
        raise RuntimeError("sensitive internal detail")

    isolated_client = TestClient(test_app, raise_server_exceptions=False)
    response = isolated_client.get("/_boom")

    assert response.status_code == 500
    body = response.json()
    assert body == {
        "status": "error",
        "detail": "An internal server error occurred.",
    }
    assert "sensitive internal detail" not in response.text


def test_settings_handles_non_boolean_debug_env(caplog) -> None:
    with caplog.at_level("WARNING"):
        settings = Settings(debug="WARN")
    assert settings.debug is False
    assert "Invalid non-boolean DEBUG value" in caplog.text
