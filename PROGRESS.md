# PROGRESS.md — La Matería Cost Manager

## Current Status
- **Active Branch**: `develop`
- **Current Phase**: Phases 1 & 2 complete -> Starting Phase 3 (SQLAlchemy models, Alembic migrations, SQLite persistence)
- **Overall Milestone**: Python 3.12 env + pinned deps + pure domain financial/commercial/comparator engines verified (22/22 unit tests passing, 91% domain branch coverage, 500×30 benchmark < 0.5s).

## Phases Overview
| Phase | Description | Status |
| --- | --- | --- |
| Phase 0 | Repo initialization, ERS preservation, shared memory docs | Done |
| Phase 1 | Python 3.12 env (`uv`), `pyproject.toml`, package layout, Ruff/Pytest | Done |
| Phase 2 | Pure domain financial proration, commercial simulator, comparator + unit tests | Done |
| Phase 3 | SQLAlchemy ORM models, SQLite pragmas/locks, Alembic migrations | In Progress |
| Phase 4 | Application services (suppliers, products, imports, expenses, calc) | Pending |
| Phase 5 | PySide6 desktop UI (shell, dashboard, masters, imports editor, results) | Pending |
| Phase 6 | Commercial simulator & quotation comparator UI + services | Pending |
| Phase 7 | Secure Excel templates, transactional import with preview, reconciled export | Pending |
| Phase 8 | Auth (Argon2id + first-admin wizard), RBAC, audit viewer, config & backups | Pending |
| Phase 9 | Full QA: reference case, edge cases, UI tests, perf benchmark, coverage >= 90% | Pending |
| Phase 10 | PyInstaller packaging (Windows/macOS), portable/local mode, GitHub Actions CI/CD | Pending |
| Phase 11 | Final documentation (`BUILD.md`, `USER_MANUAL.md`, `KNOWN_LIMITATIONS.md`, release notes) | Pending |
