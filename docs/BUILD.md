# Guía de Compilación y Empaquetado — La Matería Cost Manager

## 1. Estrategia de Distribución
Se generan distribuciones autocontenidas (`onedir` con PyInstaller) empaquetadas en `.zip` por sistema operativo y arquitectura:
- **Sin instalación obligatoria ni privilegios de administrador.**
- **Sin requerir Python, Docker, Node.js, Excel ni motores de base de datos externos.**
- **Almacenamiento seguro**: La base de datos SQLite (`la_materia.sqlite3`), respaldos y logs **nunca** se almacenan dentro del ejecutable, `_MEIPASS` ni dentro del bundle `.app`.
  - **Modo local (por defecto)**: `%LOCALAPPDATA%\LaMateriaCostManager` (Windows) o `~/Library/Application Support/LaMateriaCostManager` (macOS).
  - **Modo portable**: Crear un archivo vacío `portable.flag` junto a `LaMateria.exe` (o junto a `LaMateria.app`), o iniciar con `--portable`. Los datos se guardan en una carpeta externa `portable_data/`.

## 2. Compilación Local en Windows (x86-64)
Requisitos previos de desarrollo: `uv` instalado en Windows x86-64.

```powershell
uv sync --all-extras --frozen
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

Artefactos generados:
- `dist/LaMateria/LaMateria.exe` (carpeta autocontenida)
- `dist/LaMateria-Windows-x64-Portable.zip`
- `dist/LaMateria-Windows-x64-Portable.zip.sha256`

El script ejecuta automáticamente un `--smoke-test` sobre `LaMateria.exe` verificando arranque Qt, migración Alembic y creación de SQLite.

## 3. Compilación en macOS (Apple Silicon ARM64 e Intel x86-64)
> PyInstaller **no soporta compilación cruzada** de macOS desde Windows. Las compilaciones de macOS deben ejecutarse nativamente en macOS o mediante el workflow manual `.github/workflows/build.yml`.

```bash
uv sync --all-extras --frozen
chmod +x scripts/build_macos.sh
./scripts/build_macos.sh
```

Artefactos generados por arquitectura:
- `dist/LaMateria.app`
- `dist/LaMateria-macOS-arm64.zip` (Apple Silicon) o `dist/LaMateria-macOS-x86_64.zip` (Intel)
- Archivo `.sha256` correspondiente.

### Firma y Notarización en macOS (pendiente de certificado corporativo)
Para distribución fuera de entorno interno sin advertencias de Gatekeeper:
1. Obtener un certificado **Developer ID Application** en Apple Developer Program.
2. Firmar el bundle con `codesign --deep --force --options runtime --sign "Developer ID Application: ..." dist/LaMateria.app`.
3. Enviar a notarización con `xcrun notarytool submit` y adjuntar ticket con `xcrun stapler staple dist/LaMateria.app`.

En el MVP sin certificado comercial, el usuario puede abrir la app por primera vez mediante clic derecho → *Abrir* (macOS) o *Más información → Ejecutar de todas formas* (Windows SmartScreen).

## 4. Workflows GitHub Actions (CI/CD)
- **`.github/workflows/ci.yml`**: Se ejecuta en push/PR sobre `develop` y `main` (Ruff lint, pruebas unitarias/integración/Qt UI, cobertura `>= 90%` del dominio financiero y CLI smoke-test).
- **`.github/workflows/build.yml`**: Ejecución **manual** (`workflow_dispatch`) para compilar nativamente Windows x64, macOS ARM64 y macOS x86-64 sin consumir minutos de CI en cada commit.
- **`.github/workflows/release.yml`**: Ejecución **manual** (`workflow_dispatch`) que compila todos los objetivos, consolida `SHA256SUMS.txt` y crea un **borrador (draft)** de Release para autorización humana antes de publicar.

## 5. Registro de Compilaciones Verificadas
- **Windows x86-64**: Compilación local con `scripts/build_windows.ps1` + verificación `--smoke-test` sobre `LaMateria.exe` (2026-12-03).
- **macOS ARM64 / x86-64**: Script `scripts/build_macos.sh`, spec `BUNDLE` y workflow `build.yml` configurados y listos; compilación nativa pendiente de ejecución manual en GitHub Actions `macos-14` / `macos-13`.
