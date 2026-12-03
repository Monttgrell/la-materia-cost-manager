"""SQLAlchemy database engine, SQLite pragmas, session manager, and Alembic runner."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from la_materia.infrastructure.db.models import Base


def _configure_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA busy_timeout=5000")
    finally:
        cursor.close()


def create_database_engine(db_url: str) -> Engine:
    """Create SQLAlchemy engine with SQLite referential integrity pragmas enabled."""
    is_sqlite = db_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine = create_engine(db_url, future=True, connect_args=connect_args)
    if is_sqlite:
        event.listen(engine, "connect", _configure_sqlite_pragmas)
    return engine


def sqlite_url_for_path(db_path: Path) -> str:
    return f"sqlite:///{db_path.resolve().as_posix()}"


def _find_migrations_dir() -> Path:
    """Locate migrations/ directory both in source checkout and PyInstaller bundle."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidate = Path(sys._MEIPASS) / "migrations"
        if candidate.exists():
            return candidate
    # Source tree: .../src/la_materia/infrastructure/db/session.py -> repo root / migrations
    repo_root = Path(__file__).resolve().parents[4]
    candidate = repo_root / "migrations"
    if candidate.exists():
        return candidate
    cwd_candidate = Path.cwd() / "migrations"
    if cwd_candidate.exists():
        return cwd_candidate
    raise FileNotFoundError("No se encontró el directorio de migraciones 'migrations/'.")


def run_migrations(db_url: str) -> None:
    """Upgrade database schema to Alembic head reproducibly."""
    migrations_dir = _find_migrations_dir()
    cfg = Config()
    cfg.set_main_option("script_location", str(migrations_dir))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")


class DatabaseManager:
    """Manages SQLAlchemy engine lifecycle and atomic session scopes."""

    def __init__(self, db_path: Path | None = None, db_url: str | None = None) -> None:
        if db_url is None:
            if db_path is None:
                raise ValueError("Debe proporcionar db_path o db_url.")
            db_path.parent.mkdir(parents=True, exist_ok=True)
            db_url = sqlite_url_for_path(db_path)
        self.db_path = db_path
        self.db_url = db_url
        self.engine = create_database_engine(db_url)
        self._session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    def init_schema(self, use_migrations: bool = True) -> None:
        if use_migrations and self.db_url != "sqlite:///:memory:":
            run_migrations(self.db_url)
        else:
            Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        session = self._session_factory()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def dispose(self) -> None:
        self.engine.dispose()
