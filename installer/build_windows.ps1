# PowerShell build script for iMirror Studio Windows x64 package
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$VenvPython = Join-Path (Split-Path -Parent $ProjectRoot) ".venv\Scripts\python.exe"

if (-not (Test-Path $VenvPython)) {
    $VenvPython = "python"
}

Write-Host "Building iMirror Studio with PyInstaller..." -ForegroundColor Cyan
& $VenvPython -m PyInstaller --noconfirm --clean (Join-Path $ScriptDir "iMirrorStudio.spec")

$Iscc = Get-Command "ISCC.exe" -ErrorAction SilentlyContinue
if ($Iscc) {
    Write-Host "Compiling Windows installer with Inno Setup..." -ForegroundColor Cyan
    & $Iscc.Source (Join-Path $ScriptDir "setup.iss")
} else {
    Write-Host "Inno Setup (ISCC.exe) not found. Portable bundle created in dist\iMirrorStudio\" -ForegroundColor Yellow
}
