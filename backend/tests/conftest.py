from collections.abc import Iterator
import sys
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings
from app.db.session import dispose_database
from app.main import create_app


@pytest.fixture(autouse=True)
def reset_runtime_state(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Keep settings cache and database state isolated across tests."""
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    dispose_database()
    yield
    dispose_database()
    get_settings.cache_clear()


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Provide a FastAPI TestClient running full app lifespan."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
