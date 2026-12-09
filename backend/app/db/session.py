from collections.abc import Generator
import logging
import time

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import DatabaseUnavailableError
from app.schemas.common import DatabaseHealth

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def create_db_engine(settings: Settings) -> Engine | None:
    """Create a SQLAlchemy engine from application settings."""
    database_url = settings.sqlalchemy_database_url
    if not database_url:
        logger.warning("DATABASE_URL is not set; PostgreSQL engine was not initialized.")
        return None

    if database_url.startswith("sqlite"):
        return create_engine(
            database_url,
            echo=settings.DB_ECHO,
            connect_args={"check_same_thread": False},
        )

    return create_engine(
        database_url,
        echo=settings.DB_ECHO,
        pool_pre_ping=True,
        pool_size=settings.DB_POOL_SIZE,
        max_overflow=settings.DB_MAX_OVERFLOW,
        connect_args={"connect_timeout": settings.DB_CONNECT_TIMEOUT},
    )


def configure_database(settings: Settings | None = None) -> None:
    """Initialize or refresh the global engine and session factory."""
    global _engine, _session_factory

    dispose_database()
    resolved_settings = settings or get_settings()
    _engine = create_db_engine(resolved_settings)
    if _engine is not None:
        _session_factory = sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    else:
        _session_factory = None


def dispose_database() -> None:
    """Dispose the active SQLAlchemy engine if present."""
    global _engine, _session_factory

    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None


def get_engine() -> Engine | None:
    """Return the active SQLAlchemy engine, initializing lazily if needed."""
    if _engine is None and get_settings().sqlalchemy_database_url:
        configure_database()
    return _engine


def get_session_factory() -> sessionmaker[Session] | None:
    """Return the active sessionmaker, initializing lazily if needed."""
    if _session_factory is None and get_settings().sqlalchemy_database_url:
        configure_database()
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """Yield a scoped SQLAlchemy session for FastAPI route dependencies."""
    factory = get_session_factory()
    if factory is None:
        raise DatabaseUnavailableError(
            "Database is not configured. Set DATABASE_URL in environment variables."
        )

    db = factory()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def check_database_health() -> DatabaseHealth:
    """Execute a lightweight SELECT 1 query to verify live database connectivity."""
    settings = get_settings()
    if not settings.sqlalchemy_database_url and _engine is None:
        return DatabaseHealth(
            status="not_configured",
            connected=False,
            latency_ms=None,
            message="DATABASE_URL is not configured.",
        )

    engine = get_engine()
    if engine is None:
        return DatabaseHealth(
            status="not_configured",
            connected=False,
            latency_ms=None,
            message="DATABASE_URL is not configured.",
        )

    start = time.perf_counter()
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        return DatabaseHealth(
            status="connected",
            connected=True,
            latency_ms=elapsed_ms,
            message="PostgreSQL connection verified.",
        )
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed (%s).", type(exc).__name__)
        return DatabaseHealth(
            status="unavailable",
            connected=False,
            latency_ms=None,
            message=f"Database connection failed ({type(exc).__name__}).",
        )
