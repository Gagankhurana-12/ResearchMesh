import pytest

from app.core.config import Settings, get_settings


def test_settings_parses_comma_separated_cors_origins(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "http://localhost:5173/, https://researchmesh.vercel.app ",
    )
    get_settings.cache_clear()
    settings = Settings()

    assert settings.CORS_ORIGINS == [
        "http://localhost:5173",
        "https://researchmesh.vercel.app",
    ]


def test_settings_normalizes_postgres_urls() -> None:
    settings_pg = Settings(DATABASE_URL="postgresql://user:pass@localhost:5432/db")
    settings_legacy = Settings(DATABASE_URL="postgres://user:pass@localhost:5432/db")
    settings_empty = Settings(DATABASE_URL="   ")

    assert (
        settings_pg.sqlalchemy_database_url
        == "postgresql+psycopg://user:pass@localhost:5432/db"
    )
    assert (
        settings_legacy.sqlalchemy_database_url
        == "postgresql+psycopg://user:pass@localhost:5432/db"
    )
    assert settings_empty.DATABASE_URL is None
    assert settings_empty.sqlalchemy_database_url is None
