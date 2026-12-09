from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def test_alembic_upgrade_and_downgrade(tmp_path: Path) -> None:
    db_file = tmp_path / "migration_check.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    alembic_cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)
    try:
        inspector = inspect(engine)
        tables = set(inspector.get_table_names())
        expected_tables = {
            "users",
            "workspaces",
            "workspace_members",
            "papers",
            "document_chunks",
            "conversations",
            "messages",
            "paper_insights",
            "research_analyses",
            "alembic_version",
        }
        assert expected_tables.issubset(tables)

        paper_columns = {col["name"] for col in inspector.get_columns("papers")}
        assert {
            "file_sha256",
            "storage_backend",
            "storage_key",
            "chunk_count",
            "processed_at",
        }.issubset(paper_columns)

        message_columns = {col["name"] for col in inspector.get_columns("messages")}
        assert "evidence_metadata" in message_columns
    finally:
        engine.dispose()

    command.downgrade(alembic_cfg, "base")

    engine = create_engine(db_url)
    try:
        inspector = inspect(engine)
        remaining = set(inspector.get_table_names()) - {"alembic_version"}
        assert remaining == set()
    finally:
        engine.dispose()
