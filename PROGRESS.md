# PROGRESS.md — La Matería Cost Manager

## Current Status
- **Active Branch**: `develop`
- **Current Phase**: Application services complete -> Starting Phase 7 (Secure Excel Import/Export)
- **Overall Milestone**: Full application layer (Auth/Argon2id, RBAC, Audit, Suppliers, Products, Imports/Versioning/Close/Reopen, Commercial Simulator, Quotation Comparator, Dashboard, Settings/Backups) verified end-to-end (26/26 tests passing).

## Phases Overview
| Phase | Description | Status |
| --- | --- | --- |
| Phase 0 | Repo initialization, ERS preservation, shared memory docs | Done |
| Phase 1 | Python 3.12 env (`uv`), `pyproject.toml`, package layout, Ruff/Pytest | Done |
| Phase 2 | Pure domain financial proration, commercial simulator, comparator + unit tests | Done |
| Phase 3 | SQLAlchemy ORM models, SQLite pragmas/locks, Alembic migrations | Done |
| Phase 4 | Application services (suppliers, products, imports, expenses, calc) | Done |
| Phase 5 | PySide6 desktop UI (shell, dashboard, masters, imports editor, results) | Pending |
| Phase 6 | Commercial simulator & quotation comparator UI + services | In Progress (services done) |
| Phase 7 | Secure Excel templates, transactional import with preview, reconciled export | In Progress |
| Phase 8 | Auth (Argon2id + first-admin wizard), RBAC, audit viewer, config & backups | In Progress (services done) |
| Phase 9 | Full QA: reference case, edge cases, UI tests, perf benchmark, coverage >= 90% | Pending |
| Phase 10 | PyInstaller packaging (Windows/macOS), portable/local mode, GitHub Actions CI/CD | Pending |
| Phase 11 | Final documentation (`BUILD.md`, `USER_MANUAL.md`, `KNOWN_LIMITATIONS.md`, release notes) | Pending |
