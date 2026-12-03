# Changelog

All notable changes to **La Matería Cost Manager** are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and Conventional Commits.

## [Unreleased]

### Fixed
- **PySide6 `StrEnum` / `QComboBox` coercion bug**: Coerced `ExpenseCategory`, `ProrationMethod`, `ImportStatus`, and `UserRole` returned as plain `str` from Qt `QComboBox.currentData()`, fixing silent failure when saving import expenses, quotation expenses, status filters, and user roles.
- **Expense & line editor UX**: Added inline dialog validation before closing, defaulted empty expense description to selected category label, locked `CLP` exchange rate to `1`, auto-suggested import exchange rate on foreign currency match, supported Chilean multi-dot thousand separators (e.g. `1.250.000`), and added full error logging/display in `_persist_entries`.

## [0.1.0] - 2026-12-03 (Technical MVP Complete)

### Added
- **Shared memory & requirements**: Preserved `LM-PRR-ERS v0.1` (verbatim + Markdown), `AGENTS.md`, `GEMINI.md`, `PROGRESS.md`, `TASKS.md`, `HANDOFF.md`, `docs/ARCHITECTURE.md`, `docs/ASSUMPTIONS.md`, `docs/TRACEABILITY.md`, `docs/KNOWN_LIMITATIONS.md`, `docs/adr/ADR-001-stack-and-architecture.md`.
- **Financial & commercial domain engines** (`la_materia.domain`): Pure `Decimal` proration engine supporting Value, Quantity, Weight (normalized to kg), and Volume (normalized to m³); Largest Remainder residual allocation with deterministic tie-breaker; included/excluded expenses; restricted line scopes; weighted SKU consolidation; commercial simulator (margin, markup, gross profit disclaimer); quotation comparator with comparability warnings.
- **Persistence & migrations** (`la_materia.infrastructure`): 15 SQLAlchemy 2.x tables with `ExactDecimal`, SQLite FK/WAL pragmas, Alembic initial migration (`0001_initial`), local/portable storage resolver, single-instance OS file lock, Argon2id password hashing, consistent SQLite online backup (`sqlite3.backup`), daily auto-backup rotation, and validated restore with pre-restore safety snapshot.
- **Application services** (`la_materia.application`): Auth + first-admin setup (no default passwords), application-layer RBAC (`ADMIN` / `OPERATOR`), immutable audit trail, Suppliers, Products, Imports/Lines/Expenses/Calculation versioning/Freeze/Admin-only Reopen/Duplicate, Commercial Scenarios, Quotation Groups, real-DB Dashboard, Settings & Backups.
- **Secure Excel I/O** (`la_materia.infrastructure.excel`, `excel_service.py`): 5-sheet `.xlsx` template generator, VBA macro rejection, file/row limits, preview with errors by sheet/row/column/reason, all-or-nothing transactional import, reconciled exports with formula-injection neutralization.
- **Desktop UI** (`la_materia.presentation`): PySide6 Qt Widgets light-neutral enterprise theme with green accents, first-admin & login dialogs, 9-module sidebar navigation (Inicio, Importaciones, Productos, Proveedores, Cotizaciones, Simulador, Historial, Importar/Exportar, Configuración).
- **Packaging & CI/CD**: PyInstaller `onedir` spec (`packaging/la_materia.spec`), Windows x64 build & smoke-test script (`scripts/build_windows.ps1`), macOS native build script (`scripts/build_macos.sh`), GitHub Actions workflows (`ci.yml`, `build.yml`, `release.yml`), `docs/BUILD.md`, and `docs/USER_MANUAL.md`.
