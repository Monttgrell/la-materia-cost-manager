# TASKS.md — Prioritized Backlog

Legend: `[ ]` Pending · `[~]` In Progress · `[x]` Done · `[!]` Blocked

## Phase 0 — Foundation & Shared Memory
- [x] `T-001` Verify Git repo, branch `develop`, remote, and owner visibility authorization
- [x] `T-002` Preserve `LM-PRR-ERS v0.1` verbatim and Markdown in `docs/requirements/`
- [x] `T-003` Create `AGENTS.md`, `GEMINI.md`, `PROGRESS.md`, `TASKS.md`, `HANDOFF.md`, `CHANGELOG.md`, `README.md`, `docs/` baseline

## Phase 1 — Environment & Project Skeleton
- [x] `T-010` Provision Python 3.12 via `uv`, configure `pyproject.toml` with pinned deps & Ruff/Pytest settings
- [x] `T-011` Create modular package skeleton (`domain`, `application`, `infrastructure`, `presentation`, `shared`, `tests`, `migrations`, `packaging`, `scripts`, `.github/workflows`)

## Phase 2 — Domain Financial & Commercial Engines
- [x] `T-020` Implement unit normalization, `Decimal` rounding, and Largest Remainder allocator (`domain/`)
- [x] `T-021` Implement proration engine for 4 bases (value, quantity, weight, volume), scopes, included/excluded expenses, SKU aggregation, reconciliation (`RF-02..RF-05`, `RN-01..RN-09`)
- [x] `T-022` Implement commercial simulator (`RF-06`, `RN-10..RN-11`) and quotation comparator (`RF-07`)
- [x] `T-023` Write comprehensive unit tests (reference case, 4 bases, rounding/residuals, multi-currency, edge/error cases, perf 500×30 <= 3s, >= 90% coverage)

## Phase 3 — Persistence & Migrations
- [x] `T-030` Define SQLAlchemy 2.x schema for all 15 entities with FK constraints, indexes, exact Decimal storage
- [x] `T-031` Configure SQLite engine (FK pragma, WAL, atomic transactions, local/portable storage paths, single-instance lock file)
- [x] `T-032` Configure Alembic and generate initial migration; write migration & persistence integration tests

## Phase 4 & 8 Core — Application Services, Auth, Audit, Backups
- [x] `T-040` Implement Argon2id auth, first-admin setup, RBAC enforcement in `application/`, and immutable audit service (`RF-08`, `RNF-01`)
- [x] `T-041` Implement Suppliers & Products services with soft-deactivate and referential protection (`RF-01`, `M02`, `M03`)
- [x] `T-042` Implement Imports, Lines/Lots, Expenses, Calculation versioning, stale-flagging, close & authorized reopen (`RF-01..RF-05`, `M04..M06`)
- [x] `T-043` Implement Commercial Scenarios & Quotation Groups services (`RF-06`, `RF-07`, `M07`, `M08`)
- [x] `T-044` Implement Settings, consistent SQLite online backup (`sqlite3.backup`), daily auto-backup, and validated restore (`M11`, `RNF-04`)

## Phase 7 — Excel Import / Export
- [x] `T-050` Implement `.xlsx` template generator (suppliers, products, imports, lines, expenses) (`RF-09`, `M10`)
- [x] `T-051` Implement safe Excel reader/validator (headers, types, FKs, duplicates, preview, transactional commit, error by sheet/row/col/reason) (`RNF-07`)
- [x] `T-052` Implement reconciled Excel exporters with formula-injection neutralization + tests

## Phase 5 & 6 — PySide6 Desktop UI
- [x] `T-060` Build app bootstrap, QSS theme (HiDPI light neutral + discreet green accents), login & first-admin wizard, sidebar shell
- [x] `T-061` Build M01 Dashboard (real DB KPIs, incomplete alerts, quick actions)
- [x] `T-062` Build M02 Suppliers & M03 Products views (search, filters, CRUD, deactivate)
- [x] `T-063` Build M04/M05/M06 Imports editor (multi-line table, expenses with scope/method, live calculation breakdown, reconciliation, versions, close/reopen)
- [x] `T-064` Build M07 Commercial Simulator & M08 Quotation Comparator views
- [x] `T-065` Build M09 Audit/History, M10 Excel Import/Export (with preview/errors), and M11 Settings/Users/Backups views

## Phase 9 — Integral Verification
- [x] `T-070` Write & run pytest-qt UI tests, restart persistence test, backup/restore E2E test, and performance benchmark
- [x] `T-071` Run full `pytest --cov` (>= 90% domain) + `ruff check` with 0 errors

## Phase 10 & 11 — Packaging, CI/CD & Documentation
- [x] `T-080` Create PyInstaller spec & build scripts (`LaMateria.exe` Windows onedir + portable ZIP; macOS spec/workflow)
- [x] `T-081` Configure `.github/workflows/ci.yml`, `build.yml`, `release.yml`
- [x] `T-082` Build and smoke-test Windows portable executable locally (`LaMateria-Windows-x64-Portable.zip`, 53.62 MB)
- [x] `T-083` Complete `docs/BUILD.md`, `docs/USER_MANUAL.md`, `docs/TRACEABILITY.md`, `docs/KNOWN_LIMITATIONS.md`, `CHANGELOG.md`, `README.md`

## Post-MVP / Business Validation Pending (Human Action)
- [ ] `T-090` Trigger manual GitHub Actions workflow `Build — Native Desktop Packages` to compile & download macOS ARM64 & x86-64 `.app` ZIPs
- [ ] `T-091` Conduct UAT with a real La Matería operator and approve open business assumptions in `docs/ASSUMPTIONS.md`
- [ ] `T-092` Switch GitHub repository visibility to Private before storing real business spreadsheets or production data
