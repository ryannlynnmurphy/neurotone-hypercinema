# Builds dist\NeuroTone\NeuroTone.exe. Run from the project folder:  .\build_exe.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (-not (Test-Path .venv-build\Scripts\python.exe)) {
    py -3 -m venv .venv-build
}
.\.venv-build\Scripts\python.exe -m pip install --quiet --upgrade pip
.\.venv-build\Scripts\python.exe -m pip install --quiet -r requirements-app.txt
.\.venv-build\Scripts\python.exe -m PyInstaller --noconfirm --clean NeuroTone.spec
Write-Host ""
Write-Host "Done. Open dist\NeuroTone\NeuroTone.exe"
