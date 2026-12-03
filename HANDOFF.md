# HANDOFF.md — Session Checkpoint

- **Last Updated**: 2026-12-03
- **Branch**: `develop`
- **Current Task**: Fixed expense saving bug (Qt `QComboBox.currentData()` returning plain `str` for Python `StrEnum`) across Imports, Quotations, Status filter, and Settings/Users, plus inline dialog validation & multi-dot thousand parsing (31/31 tests passing).
- **Next Task**:
  1. `T-090` — Optionally trigger manual GitHub Actions workflow `.github/workflows/build.yml` for native macOS ARM64 / x86-64 `.app` ZIP artifacts.
  2. `T-091` — Business UAT with a real La Matería operator and review of `docs/ASSUMPTIONS.md` before merging `develop` -> `main`.

## Relevant Files
- Core entry & UI: `src/la_materia/main.py`, `src/la_materia/presentation/{theme,widgets,main_window}.py`, `src/la_materia/presentation/views/*.py`
- Domain engine: `src/la_materia/domain/{units,rounding,proration,commercial,comparator}.py`
- Application layer: `src/la_materia/application/{container,security,audit}.py`, `src/la_materia/application/services/*.py`
- Persistence & Excel: `src/la_materia/infrastructure/{storage.py,security/passwords.py,db/*,excel/*}`, `migrations/`
- Packaging & CI/CD: `packaging/la_materia.spec`, `scripts/{build_windows.ps1,build_macos.sh}`, `.github/workflows/{ci,build,release}.yml`
- Docs: `docs/{BUILD,USER_MANUAL,TRACEABILITY,ARCHITECTURE,ASSUMPTIONS,KNOWN_LIMITATIONS}.md`

## Verified Tests & Builds
- `.venv\Scripts\ruff.exe check src tests` -> `All checks passed!` (0 errors).
- `QT_QPA_PLATFORM=offscreen .venv\Scripts\pytest.exe --cov=la_materia.domain --cov-fail-under=90` -> `30 passed in 7.11s`, `90.91%` domain branch coverage.
- Local Windows x64 PyInstaller build: `dist/LaMateria/LaMateria.exe` & `dist/LaMateria-Windows-x64-Portable.zip` (`53.62 MB`, SHA-256 `82F91C6CEC820FEFBC3D31EBC5E3D4E98C3C2D7EB199717D95916829DCC4684E`), verified with `--smoke-test` in both `--data-dir` and `--portable` modes (exit code 0).

## Known Limitations & Pending Approvals
- macOS `.app` builds require running on native macOS runners (`build.yml` manual dispatch) because PyInstaller does not cross-compile macOS from Windows.
- Code signing/notarization certificates are not configured in MVP.
- Business approval of `LM-PRR-ERS v0.1` assumptions (`docs/ASSUMPTIONS.md`) is pending.
