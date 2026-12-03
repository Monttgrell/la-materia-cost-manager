# HANDOFF.md — Session Checkpoint

- **Last Updated**: 2026-12-03
- **Branch**: `develop`
- **Last Pushed Commit**: `869192e` (initial commit — Phase 0 commit pending)
- **Current Task**: Phase 3 complete (`T-030`..`T-032`). All 25 unit + integration tests passing, Ruff clean.
- **Next Task**: `T-040`..`T-044` — Application services (Auth/Argon2id/RBAC, Audit, Suppliers, Products, Imports/Calculation/Versioning/Close/Reopen, Commercial Scenarios, Quotation Groups, Settings & Backups).

## Relevant Files
- `alembic.ini`, `migrations/env.py`, `migrations/versions/0001_initial_initial_schema.py`
- `src/la_materia/infrastructure/{storage.py,security/passwords.py}`
- `src/la_materia/infrastructure/db/{types,models,session,backup}.py`
- `tests/integration/test_persistence_and_migrations.py`

## Tests & Commands
- `.venv\Scripts\pytest.exe` -> 25 passed.
- `.venv\Scripts\ruff.exe check src tests` -> 0 errors.

## Known Blockers / Decisions
- Repository `Monttgrell/la-materia-cost-manager` is currently public; owner explicitly authorized working in the public repository on 2026-12-03. Strictly never commit real business data, credentials, `.db`/`.sqlite*`, or `.env`.
