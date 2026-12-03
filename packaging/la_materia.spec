# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir specification for La Matería Cost Manager (Windows & macOS)."""

import sys
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent
ENTRY = ROOT / "src" / "la_materia" / "main.py"

datas = [
    (str(ROOT / "migrations"), "migrations"),
    (str(ROOT / "alembic.ini"), "."),
]

hiddenimports = [
    "sqlalchemy.dialects.sqlite",
    "sqlalchemy.sql.default_comparator",
    "alembic",
    "argon2",
    "_cffi_backend",
    "openpyxl",
    "la_materia.infrastructure.db.types",
    "la_materia.infrastructure.db.models",
]

a = Analysis(
    [str(ENTRY)],
    pathex=[str(ROOT / "src")],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "scipy", "IPython"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="LaMateria",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="LaMateria",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="LaMateria.app",
        icon=None,
        bundle_identifier="cl.lamateria.costmanager",
        info_plist={
            "CFBundleName": "La Matería Cost Manager",
            "CFBundleDisplayName": "La Matería Cost Manager",
            "CFBundleShortVersionString": "0.1.0",
            "CFBundleVersion": "0.1.0",
            "NSHighResolutionCapable": True,
        },
    )
