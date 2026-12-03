# ADR-001: Stack Tecnológico y Arquitectura Monolito Modular

- **Estado**: Aceptado
- **Fecha**: 2026-12-03

## Contexto
La Matería requiere una aplicación de escritorio offline-first, multiplataforma (Windows x86-64 y macOS ARM64/x86-64), portable, persistente y auditable para calcular costos reales de importación, sin exigir al usuario final instalar Python, Docker ni motores de base de datos.

## Decisión
1. **Lenguaje y entorno**: Python 3.12 (estable y ampliamente soportado por ruedas precompiladas de PySide6, PyInstaller y `argon2-cffi`), gestionado con `uv` y versiones fijadas en `pyproject.toml` / `uv.lock`.
2. **Interfaz gráfica**: PySide6 (Qt Widgets, licencia LGPLv3 compatible con redistribución dinámica vía PyInstaller).
3. **Persistencia**: SQLite embebido con SQLAlchemy 2.x + Alembic, almacenamiento exacto de `Decimal` mediante tipo `ExactDecimal` (texto normalizado en SQLite, fácil migración a `NUMERIC` en PostgreSQL).
4. **Seguridad**: Argon2id (`argon2-cffi`, licencia MIT), Pydantic v2 (MIT), OpenPyXL (MIT).
5. **Arquitectura**: Monolito modular dividido en `domain`, `application`, `infrastructure`, `presentation` y `shared`. El dominio financiero es 100% agnóstico de persistencia y UI.
6. **Empaquetado**: PyInstaller en modo `onedir` autocontenido (empaquetado en ZIP portable) por mayor fiabilidad y arranque rápido en Windows/macOS.

## Consecuencias
- **Positivas**: Cero infraestructura externa, excelente testabilidad del motor financiero, camino limpio hacia PostgreSQL y API futura, licencias compatibles.
- **Compromisos**: Sin soporte de edición simultánea en red sobre SQLite; compilación nativa por sistema operativo en CI (GitHub Actions).
