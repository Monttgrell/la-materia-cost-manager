<#
.SYNOPSIS
    Build self-contained Windows x86-64 distribution (LaMateria.exe + portable ZIP) and smoke-test it.
#>
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$PyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $PyInstaller)) {
    throw "PyInstaller no encontrado en .venv. Ejecute 'uv sync --all-extras' primero."
}

Write-Host "[1/4] Compilando LaMateria.exe (onedir) con PyInstaller..."
& $PyInstaller --clean --noconfirm "packaging\la_materia.spec"

$DistDir = Join-Path $Root "dist\LaMateria"
$ExePath = Join-Path $DistDir "LaMateria.exe"
if (-not (Test-Path $ExePath)) {
    throw "No se generó $ExePath"
}

Write-Host "[2/4] Agregando guía de modo portable..."
@"
LA MATERÍA COST MANAGER — DISTRIBUCIÓN WINDOWS PORTABLE
=======================================================
- Ejecute LaMateria.exe sin necesidad de instalar Python ni privilegios de administrador.
- Modo local (por defecto): guarda la base SQLite y respaldos en %LOCALAPPDATA%\LaMateriaCostManager.
- Modo portable: cree un archivo vacío llamado 'portable.flag' en esta misma carpeta (junto a LaMateria.exe)
  o ejecute 'LaMateria.exe --portable'. Los datos se guardarán en la subcarpeta 'portable_data\'.
- No abra simultáneamente la misma base de datos desde carpetas sincronizadas (OneDrive/Drive) o red.
"@ | Set-Content -Path (Join-Path $DistDir "LEEME_PORTABLE.txt") -Encoding UTF8

Write-Host "[3/4] Ejecutando smoke-test del ejecutable..."
$SmokeData = Join-Path $Root "build\smoke_exe_data"
if (Test-Path $SmokeData) { Remove-Item -Recurse -Force $SmokeData }
$env:QT_QPA_PLATFORM = "offscreen"
$proc = Start-Process -FilePath $ExePath -ArgumentList "--smoke-test", "--data-dir", $SmokeData -Wait -PassThru
if ($proc.ExitCode -ne 0) {
    throw "Smoke test de LaMateria.exe falló con código $($proc.ExitCode)"
}
if (-not (Test-Path (Join-Path $SmokeData "la_materia.sqlite3"))) {
    throw "Smoke test no inicializó la base de datos SQLite esperada."
}
Remove-Item -Recurse -Force $SmokeData

Write-Host "[4/4] Empaquetando ZIP portable..."
$ZipPath = Join-Path $Root "dist\LaMateria-Windows-x64-Portable.zip"
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $DistDir,
    $ZipPath,
    [System.IO.Compression.CompressionLevel]::Optimal,
    $true
)

$Hash = (Get-FileHash -Path $ZipPath -Algorithm SHA256).Hash
"$Hash  LaMateria-Windows-x64-Portable.zip" | Set-Content -Path "$ZipPath.sha256" -Encoding ASCII

Write-Host "Compilación exitosa: $ZipPath"
Write-Host "SHA256: $Hash"
