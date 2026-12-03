"""Local and portable storage path resolution plus single-instance lock management."""

from __future__ import annotations

import contextlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from la_materia.shared.exceptions import ConcurrencyError

APP_DIR_NAME = "LaMateriaCostManager"
PORTABLE_FLAG_NAME = "portable.flag"
DB_FILENAME = "la_materia.sqlite3"


@dataclass(frozen=True)
class StoragePaths:
    mode: str  # "portable" | "local" | "custom"
    base_dir: Path
    db_path: Path
    backups_dir: Path
    logs_dir: Path
    lock_path: Path

    def ensure_dirs(self) -> None:
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)


def _executable_external_dir() -> Path:
    """Return directory external to PyInstaller executable or macOS .app bundle."""
    if getattr(sys, "frozen", False):
        exe_path = Path(sys.executable).resolve()
        # On macOS .app bundle: .../LaMateria.app/Contents/MacOS/LaMateria -> parent of .app
        for parent in exe_path.parents:
            if parent.suffix == ".app":
                return parent.parent
        return exe_path.parent
    return Path.cwd().resolve()


def _default_local_app_data_dir() -> Path:
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            return Path(local_app) / APP_DIR_NAME
        return Path.home() / "AppData" / "Local" / APP_DIR_NAME
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg) / APP_DIR_NAME
    return Path.home() / ".local" / "share" / APP_DIR_NAME


def resolve_storage_paths(
    custom_data_dir: Path | None = None,
    force_portable: bool = False,
) -> StoragePaths:
    """Resolve safe external data paths (never inside PyInstaller _MEIPASS or .app bundle)."""
    env_dir = os.environ.get("LAMATERIA_DATA_DIR")
    if custom_data_dir is not None:
        base_dir = Path(custom_data_dir).resolve()
        mode = "custom"
    elif env_dir:
        base_dir = Path(env_dir).expanduser().resolve()
        mode = "custom"
    else:
        ext_dir = _executable_external_dir()
        if force_portable or (ext_dir / PORTABLE_FLAG_NAME).exists():
            base_dir = ext_dir / "portable_data"
            mode = "portable"
        else:
            base_dir = _default_local_app_data_dir()
            mode = "local"

    return StoragePaths(
        mode=mode,
        base_dir=base_dir,
        db_path=base_dir / DB_FILENAME,
        backups_dir=base_dir / "backups",
        logs_dir=base_dir / "logs",
        lock_path=base_dir / "app.lock",
    )


class SingleInstanceLock:
    """Advisory OS file lock preventing concurrent local instances on the same SQLite DB."""

    def __init__(self, lock_path: Path) -> None:
        self.lock_path = lock_path
        self._fp = None

    def acquire(self) -> None:
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        fp = open(self.lock_path, "a+", encoding="utf-8")  # noqa: SIM115
        try:
            if sys.platform == "win32":
                import msvcrt

                fp.seek(0)
                try:
                    msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as exc:
                    fp.close()
                    raise ConcurrencyError(
                        "Ya existe otra instancia de La Matería Cost Manager abierta "
                        f"usando el directorio de datos '{self.lock_path.parent}'. "
                        "Cierre la otra ventana antes de continuar."
                    ) from exc
            else:
                import fcntl

                try:
                    fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as exc:
                    fp.close()
                    raise ConcurrencyError(
                        "Ya existe otra instancia de La Matería Cost Manager abierta "
                        f"usando el directorio de datos '{self.lock_path.parent}'."
                    ) from exc

            fp.seek(0)
            fp.truncate()
            fp.write(f"pid={os.getpid()}\n")
            fp.flush()
            self._fp = fp
        except ConcurrencyError:
            raise
        except Exception:
            fp.close()
            raise

    def release(self) -> None:
        if self._fp is None:
            return
        try:
            if sys.platform == "win32":
                import msvcrt

                self._fp.seek(0)
                with contextlib.suppress(OSError):
                    msvcrt.locking(self._fp.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                with contextlib.suppress(OSError):
                    fcntl.flock(self._fp.fileno(), fcntl.LOCK_UN)
        finally:
            self._fp.close()
            self._fp = None
