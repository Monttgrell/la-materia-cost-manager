"""Consistent SQLite online backup, integrity verification, rotation, and validated restore."""

from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from la_materia.shared.exceptions import BackupError

REQUIRED_TABLES = {
    "users",
    "suppliers",
    "products",
    "import_operations",
    "import_lines",
    "import_expenses",
    "calculation_versions",
    "audit_logs",
    "app_settings",
}


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    created_at: datetime
    size_bytes: int
    is_auto: bool


def verify_sqlite_integrity(db_file: Path) -> None:
    """Verify SQLite file readability, integrity_check, and required schema tables."""
    if not db_file.exists() or not db_file.is_file():
        raise BackupError(f"El archivo de respaldo no existe: '{db_file}'.")
    if db_file.stat().st_size == 0:
        raise BackupError("El archivo de respaldo está vacío.")

    try:
        conn = sqlite3.connect(f"file:{db_file.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise BackupError(f"El archivo no es una base SQLite válida: {exc}") from exc

    try:
        cur = conn.cursor()
        row = cur.execute("PRAGMA integrity_check").fetchone()
        if not row or row[0] != "ok":
            raise BackupError(f"Falló la verificación de integridad SQLite: {row}")

        tables = {
            r[0]
            for r in cur.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        missing = REQUIRED_TABLES - tables
        if missing:
            raise BackupError(
                "El archivo de respaldo no corresponde a un esquema completo de La Matería "
                f"(faltan tablas: {', '.join(sorted(missing))})."
            )
    except sqlite3.Error as exc:
        raise BackupError(f"Error al validar el archivo SQLite: {exc}") from exc
    finally:
        conn.close()


def create_sqlite_backup(
    source_db: Path,
    backups_dir: Path,
    prefix: str = "manual",
    retention_count: int = 30,
) -> Path:
    """Create a consistent point-in-time SQLite backup using sqlite3.Connection.backup()."""
    if not source_db.exists():
        raise BackupError(f"No existe la base de datos origen: '{source_db}'.")

    backups_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
    target = backups_dir / f"la_materia_{prefix}_{timestamp}.sqlite3"

    src_conn = sqlite3.connect(source_db)
    dst_conn = sqlite3.connect(target)
    try:
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except sqlite3.Error as exc:
        dst_conn.close()
        if target.exists():
            target.unlink()
        raise BackupError(f"Error al generar respaldo SQLite: {exc}") from exc
    finally:
        dst_conn.close()
        src_conn.close()

    verify_sqlite_integrity(target)

    if prefix == "auto" and retention_count > 0:
        auto_files = sorted(
            backups_dir.glob("la_materia_auto_*.sqlite3"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old_file in auto_files[retention_count:]:
            old_file.unlink(missing_ok=True)

    return target


def restore_sqlite_backup(
    backup_file: Path,
    target_db: Path,
    backups_dir: Path,
) -> Path:
    """Validate backup integrity, save a pre-restore safety snapshot, and restore atomically."""
    verify_sqlite_integrity(backup_file)

    safety_backup: Path | None = None
    if target_db.exists():
        safety_backup = create_sqlite_backup(
            source_db=target_db,
            backups_dir=backups_dir,
            prefix="pre_restore",
            retention_count=0,
        )

    # Remove stale WAL/SHM sidecar files before replacing DB
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{target_db}{suffix}")
        sidecar.unlink(missing_ok=True)

    tmp_target = target_db.with_suffix(".restore_tmp")
    try:
        shutil.copy2(backup_file, tmp_target)
        verify_sqlite_integrity(tmp_target)
        tmp_target.replace(target_db)
    except Exception as exc:
        tmp_target.unlink(missing_ok=True)
        raise BackupError(f"No se pudo completar la restauración: {exc}") from exc

    return safety_backup or target_db


def list_backups(backups_dir: Path) -> list[BackupInfo]:
    if not backups_dir.exists():
        return []
    items: list[BackupInfo] = []
    paths = sorted(
        backups_dir.glob("*.sqlite3"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for path in paths:
        stat = path.stat()
        items.append(
            BackupInfo(
                path=path,
                created_at=datetime.fromtimestamp(stat.st_mtime),
                size_bytes=stat.st_size,
                is_auto="_auto_" in path.name,
            )
        )
    return items


def needs_daily_auto_backup(backups_dir: Path) -> bool:
    """Return True if no automatic backup has been generated today (local date)."""
    if not backups_dir.exists():
        return True
    today = datetime.now().date()
    for path in backups_dir.glob("la_materia_auto_*.sqlite3"):
        if datetime.fromtimestamp(path.stat().st_mtime).date() == today:
            return False
    return True
