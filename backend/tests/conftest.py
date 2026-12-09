from collections.abc import Iterator
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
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


@pytest.fixture
def db_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Provide a TestClient backed by an isolated Alembic-migrated database."""
    db_file = tmp_path / "test_researchmesh.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv(
        "JWT_SECRET_KEY", "test-secret-key-for-unit-tests-at-least-32-chars"
    )
    get_settings.cache_clear()

    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
