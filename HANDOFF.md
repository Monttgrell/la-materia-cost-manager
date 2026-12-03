# HANDOFF.md — Session Checkpoint

- **Last Updated**: 2026-12-03
- **Branch**: `develop`
- **Last Pushed Commit**: `869192e` (initial commit — Phase 0 commit pending)
- **Current Task**: Phases 1 & 2 complete (`T-010`..`T-023`). Domain engine verified (22/22 tests, 91% domain coverage, Ruff clean).
- **Next Task**: `T-030`..`T-032` — SQLAlchemy 2.x ORM models, SQLite pragmas/lock/storage paths, Alembic initial migration, and persistence tests.

## Relevant Files
- `pyproject.toml`, `uv.lock`, `.python-version`
- `src/la_materia/shared/{enums,exceptions,formatting,logging_config}.py`
- `src/la_materia/domain/{units,rounding,proration,commercial,comparator}.py`
- `tests/unit/test_{proration,commercial,comparator,performance,formatting_and_units}.py`

## Tests & Commands
- `.venv\Scripts\pytest.exe tests/unit --cov=la_materia.domain` -> 22 passed, 91% coverage.
- `.venv\Scripts\ruff.exe check src tests` -> 0 errors.

## Known Blockers / Decisions
- Repository `Monttgrell/la-materia-cost-manager` is currently public; owner explicitly authorized working in the public repository on 2026-12-03. Strictly never commit real business data, credentials, `.db`/`.sqlite*`, or `.env`.
