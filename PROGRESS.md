# PROGRESS.md — La Matería Cost Manager

## Current Status
- **Active Branch**: `develop`
- **Current Phase**: **Technical MVP Complete (Phases 0–11 verified)**
- **Business Approval**: Pending real operator UAT and validation of assumptions in `docs/ASSUMPTIONS.md`.

## Phases Overview
| Phase | Description | Status |
| --- | --- | --- |
| Phase 0 | Repo initialization, ERS preservation, shared memory docs | Done |
| Phase 1 | Python 3.12 env (`uv`), `pyproject.toml`, package layout, Ruff/Pytest | Done |
| Phase 2 | Pure domain financial proration, commercial simulator, comparator + unit tests | Done |
| Phase 3 | SQLAlchemy ORM models, SQLite pragmas/locks, Alembic migrations | Done |
| Phase 4 | Application services (suppliers, products, imports, expenses, calc) | Done |
| Phase 5 | PySide6 desktop UI (shell, dashboard, masters, imports editor, results) | Done |
| Phase 6 | Commercial simulator & quotation comparator UI + services | Done |
| Phase 7 | Secure Excel templates, transactional import with preview, reconciled export | Done |
| Phase 8 | Auth (Argon2id + first-admin wizard), RBAC, audit viewer, config & backups | Done |
| Phase 9 | Full QA: 30/30 tests passing, 90.91% domain coverage, 0 Ruff errors, perf < 0.5s | Done |
| Phase 10 | PyInstaller Windows build verified (`53.62 MB` portable ZIP) + macOS/CI/CD workflows | Done |
| Phase 11 | Final docs (`BUILD.md`, `USER_MANUAL.md`, `TRACEABILITY.md`, `CHANGELOG.md`) | Done |
