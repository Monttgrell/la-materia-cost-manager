#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ARCH="$(uname -m)"
echo "[1/4] Building LaMateria.app on macOS ($ARCH) with PyInstaller..."
uv run pyinstaller --clean --noconfirm packaging/la_materia.spec

APP_BUNDLE="$ROOT/dist/LaMateria.app"
BIN_PATH="$APP_BUNDLE/Contents/MacOS/LaMateria"
if [[ ! -x "$BIN_PATH" ]]; then
  echo "ERROR: Expected binary not found at $BIN_PATH" >&2
  exit 1
fi

echo "[2/4] Running smoke-test on compiled LaMateria.app..."
SMOKE_DIR="$ROOT/build/smoke_macos_data"
rm -rf "$SMOKE_DIR"
QT_QPA_PLATFORM=offscreen "$BIN_PATH" --smoke-test --data-dir "$SMOKE_DIR"
test -f "$SMOKE_DIR/la_materia.sqlite3"
rm -rf "$SMOKE_DIR"

echo "[3/4] Packaging ZIP for macOS-$ARCH..."
ZIP_NAME="LaMateria-macOS-${ARCH}.zip"
ZIP_PATH="$ROOT/dist/$ZIP_NAME"
rm -f "$ZIP_PATH"
(cd "$ROOT/dist" && ditto -c -k --sequesterRsrc --keepParent "LaMateria.app" "$ZIP_NAME")

echo "[4/4] Generating SHA-256 checksum..."
shasum -a 256 "$ZIP_PATH" > "${ZIP_PATH}.sha256"
echo "Build complete: $ZIP_PATH"
cat "${ZIP_PATH}.sha256"
