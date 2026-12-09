from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.core.config import get_settings
from app.db.session import get_db
from app.main import create_app


def test_health_when_database_not_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    get_settings.cache_clear()

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"]["status"] == "not_configured"
    assert payload["database"]["connected"] is False


def test_health_when_database_connected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "health_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    get_settings.cache_clear()

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "healthy"
    assert payload["database"]["status"] == "connected"
    assert payload["database"]["connected"] is True
    assert isinstance(payload["database"]["latency_ms"], float)


def test_health_when_database_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret = "super_secret_password"
    monkeypatch.setenv(
        "DATABASE_URL",
        f"postgresql+psycopg://user:{secret}@127.0.0.1:59999/nonexistent",
    )
    monkeypatch.setenv("DB_CONNECT_TIMEOUT", "1")
    get_settings.cache_clear()

    with TestClient(create_app()) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["database"]["status"] == "unavailable"
    assert payload["database"]["connected"] is False
    assert secret not in response.text


def test_get_db_yields_and_closes_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_file = tmp_path / "session_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    get_settings.cache_clear()

    with TestClient(create_app()):
        generator = get_db()
        session = next(generator)
        assert session.is_active
        with pytest.raises(StopIteration):
            next(generator)
