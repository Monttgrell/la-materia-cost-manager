# La Matería Cost Manager

Aplicación empresarial de escritorio offline-first para calcular el costo real de adquisición de productos importados, prorratear gastos por múltiples bases, simular rentabilidad comercial, comparar cotizaciones, mantener historial auditable e intercambiar datos con Excel.

## Requisitos clave
- **Multiplataforma y portable**: Windows (x86-64) y macOS (ARM64 / x86-64) mediante paquetes autónomos PyInstaller.
- **Offline-first y persistente**: SQLite local (modo local estándar o modo portable) con respaldos consistentes y restauración validada.
- **Exactitud financiera**: aritmética exacta `Decimal`, conciliación al peso CLP mediante método de mayores restos, historial inmutable de versiones de cálculo.
- **Seguridad local**: autenticación con Argon2id, control de acceso por rol (Administrador / Operador) en capa de aplicación, manejo seguro de archivos `.xlsx`.

## Stack técnico
- Python 3.12+, PySide6 (Qt Widgets)
- SQLAlchemy 2.x, Alembic, SQLite
- Pydantic v2, OpenPyXL, Argon2id (`argon2-cffi`)
- Pytest, pytest-qt, Ruff, PyInstaller

## Desarrollo rápido
```bash
uv sync --all-extras
uv run pytest
uv run ruff check src tests
uv run python -m la_materia
```

## Documentación
- Especificación de requisitos: [docs/requirements/LM-PRR-ERS-v0.1.md](docs/requirements/LM-PRR-ERS-v0.1.md)
- Arquitectura: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Supuestos pendientes de validación: [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md)
- Matriz de trazabilidad: [docs/TRACEABILITY.md](docs/TRACEABILITY.md)
- Empaquetado y compilación: [docs/BUILD.md](docs/BUILD.md)
- Manual de usuario: [docs/USER_MANUAL.md](docs/USER_MANUAL.md)
- Limitaciones conocidas: [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md)
