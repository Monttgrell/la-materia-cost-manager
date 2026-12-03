# PROGRESS.md — La Matería Cost Manager

## Current Status
- **Active Branch**: `develop`
- **Current Phase**: Phase 3 complete -> Starting Phase 4 & 8 core (Application services, RBAC, audit, backups)
- **Overall Milestone**: 15 SQLAlchemy ORM models, ExactDecimal, SQLite FK/WAL/lock, online backups, and Alembic initial migration verified (25/25 tests passing).

## Phases Overview
| Phase | Description | Status |
| --- | --- | --- |
| Phase 0 | Repo initialization, ERS preservation, shared memory docs | Done |
| Phase 1 | Python 3.12 env (`uv`), `pyproject.toml`, package layout, Ruff/Pytest | Done |
| Phase 2 | Pure domain financial proration, commercial simulator, comparator + unit tests | Done |
| Phase 3 | SQLAlchemy ORM models, SQLite pragmas/locks, Alembic migrations | Done |
| Phase 4 | Application services (suppliers, products, imports, expenses, calc) | In Progress |
| Phase 5 | PySide6 desktop UI (shell, dashboard, masters, imports editor, results) | Pending |
| Phase 6 | Commercial simulator & quotation comparator UI + services | Pending |
| Phase 7 | Secure Excel templates, transactional import with preview, reconciled export | Pending |
| Phase 8 | Auth (Argon2id + first-admin wizard), RBAC, audit viewer, config & backups | Pending |
| Phase 9 | Full QA: reference case, edge cases, UI tests, perf benchmark, coverage >= 90% | Pending |
| Phase 10 | PyInstaller packaging (Windows/macOS), portable/local mode, GitHub Actions CI/CD | Pending |
| Phase 11 | Final documentation (`BUILD.md`, `USER_MANUAL.md`, `KNOWN_LIMITATIONS.md`, release notes) | Pending |
