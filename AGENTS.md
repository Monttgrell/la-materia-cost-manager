# AGENTS.md — La Matería Cost Manager

Permanent engineering charter and shared multi-agent protocol for **La Matería Cost Manager**.

## 1. Mission & Source of Truth
- **Repository**: `https://github.com/Monttgrell/la-materia-cost-manager` (authorized by owner to operate while public; **never commit real business data, customer/supplier records, `.db`/`.sqlite*`, `.env`, tokens, or credentials**).
- **Requirements**: `docs/requirements/LM-PRR-ERS-v0.1.md` (verbatim source in `docs/requirements/LM-PRR-ERS-v0.1.txt`). RF-01 through RF-09 and RN-01 through RN-11 are mandatory.
- **Working branch**: `develop` only. Never push directly to `main`, never force-push, never run destructive resets.

## 2. Architecture & Stack
- **Stack**: Python 3.12 (pinned via `pyproject.toml` / `uv.lock`), PySide6 (Qt Widgets), SQLite + SQLAlchemy 2.x + Alembic, Pydantic v2, OpenPyXL, `decimal.Decimal`, Argon2id (`argon2-cffi`), Pytest + pytest-qt, Ruff, PyInstaller, GitHub Actions.
- **Modular monolith**:
  - `src/la_materia/domain/` — Pure financial proration engine, commercial simulator, quotation comparator, value objects, domain rules. **Zero dependency on SQLite, SQLAlchemy, or PySide6.**
  - `src/la_materia/application/` — Use cases, DTOs, RBAC authorization, transactional workflows, audit logging, Excel orchestration, backup/restore coordination.
  - `src/la_materia/infrastructure/` — SQLAlchemy ORM models, SQLite session/lock/backup manager, Alembic migrations, Argon2id password hashing, OpenPyXL adapter, local/portable storage paths.
  - `src/la_materia/presentation/` — PySide6 Qt Widgets UI (Spanish labels), views, dialogs, models, themes.
  - `src/la_materia/shared/` — Constants, exceptions, logging setup, unit normalization, formatting utilities.
- **Language rule**: English for code identifiers, docstrings, comments, commits; Spanish for all end-user UI strings and user-facing validation messages.

## 3. Financial & Data Integrity Rules (Non-Negotiable)
- Always use `decimal.Decimal` (never `float`) for monetary amounts, exchange rates, quantities, weights, volumes, margins, markups.
- Store exact decimal strings/numerics in SQLite without precision loss.
- Base currency: `CLP` (`exchange_rate = Decimal("1")` for CLP).
- Rounding policy: CLP totals rounded to integer pesos (`ROUND_HALF_UP`), unit costs kept at `>= 4` internal decimals, monetary residuals distributed via **Largest Remainder Method** with deterministic tie-breaker by ascending `line_id`.
- Exact reconciliation required: `sum(allocated_j) == converted_expense_j` and `sum(line_total_cost) == sum(merchandise_clp) + sum(included_expenses_clp)`.
- Block zero denominators, missing weight/volume on eligible lines, incompatible quantity units, negative amounts, or non-positive quantities/exchange rates. Never silently substitute missing values with zero.
- Never automate unvalidated tax rules; expenses/taxes have explicit `include_in_cost` flag.
- Closed import operations keep immutable calculation snapshots; reopening requires authorized role and creates a new revision without deleting prior versions.
- Authorization enforced in `application/` layer, not UI-only.
- Excel security: `data_only=True`, no macros/formulas execution, file size limits, formula-injection neutralization (`=`, `+`, `-`, `@`, tab/CR) on text exports, transactional all-or-nothing imports.

## 4. Multi-Agent Session Protocol
Before starting work:
1. Run `git status`, verify branch is `develop`, pull with `git pull --ff-only` if safe.
2. Read `AGENTS.md`, `HANDOFF.md`, and `TASKS.md` (avoid re-reading the entire repo).

During work:
- Work in small verifiable tasks; run targeted tests during implementation and full suite at milestones.
- Update `TASKS.md`, `PROGRESS.md`, and `HANDOFF.md` before each checkpoint.
- Use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `build:`, `ci:`, `chore:`).
- Push checkpoints frequently to `origin develop` and verify push succeeded.
- Never mark a task done without running verification tests/checks.

## 5. MVP Scope Exclusions
Do not implement: Facto integration, e-invoicing, physical inventory, POS, AWS/cloud, microservices, mobile app, AI, OCR, remote sync, automatic tax calculation, or automatic FX lookup.
