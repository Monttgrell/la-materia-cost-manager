# Architecture — La Matería Cost Manager

## 1. Architectural Style
Modular Monolith with strict unidirectional dependencies:

```
presentation (PySide6) -> application (Use Cases, RBAC, Audit) -> domain (Pure Financial Engine)
                                       |
                                       v
                         infrastructure (SQLite/SQLAlchemy, OpenPyXL, Argon2id, Storage/Backups)
```

- **`src/la_materia/domain/`**: Pure Python + `decimal.Decimal` + Pydantic/dataclasses. Zero dependency on SQLAlchemy, SQLite, OpenPyXL, or PySide6. Implements `ProrationEngine`, `CommercialSimulator`, `QuotationComparator`, unit normalization, and Largest Remainder rounding.
- **`src/la_materia/application/`**: Orchestrates transactions, enforces RBAC permissions (`AuthorizationService`), writes immutable audit records (`AuditService`), manages calculation versioning/freezing/reopening, Excel workflows, and SQLite backup/restore.
- **`src/la_materia/infrastructure/`**: SQLAlchemy 2.x ORM models using custom `ExactDecimal` TypeDecorator (stores exact normalized decimal strings in SQLite, compatible with PostgreSQL `NUMERIC`), Alembic migrations, SQLite connection pragmas (`foreign_keys=ON`, `journal_mode=WAL`), single-instance lock file, Argon2id password hashing, OpenPyXL adapter, local/portable path resolver.
- **`src/la_materia/presentation/`**: PySide6 Qt Widgets desktop application in Spanish, HiDPI-aware, clean neutral styling with discreet green accents, non-blocking dialogs, real DB dashboard, editable tables, breakdown/reconciliation views.
- **`src/la_materia/shared/`**: Cross-cutting constants, custom exception hierarchy, unit conversion tables, Chilean/CLP formatting helpers, structured logging without secrets.

## 2. Database Portability (SQLite -> PostgreSQL Readiness)
- All ORM models use SQLAlchemy 2.x typed mappings and standard SQL types (`String`, `Integer`, `Boolean`, `Date`, `DateTime`, `Text`, `ExactDecimal`).
- No raw SQLite-only SQL inside domain or application layers.
- All database access passes through SQLAlchemy `Session` / unit-of-work context managers.
- Alembic manages schema migrations cleanly across environments.

## 3. Storage Modes & Single-Instance Safety
- **Local mode (default)**: Uses OS-standard application data directory (`%LOCALAPPDATA%/LaMateriaCostManager` on Windows, `~/Library/Application Support/LaMateriaCostManager` on macOS).
- **Portable mode**: Activated when a `portable.flag` marker exists next to the executable (or via `--portable` / `LAMATERIA_DATA_DIR` env var). Stores DB, backups, and logs in an external `data/` folder next to the executable — never inside PyInstaller's `_MEIPASS` temp directory or macOS `.app` bundle.
- **Concurrency safety**: Acquires an OS-level lock file (`app.lock`) per data directory on startup to prevent simultaneous multi-instance corruption; also supports optimistic version checking (`row_version`) on editable entities.
