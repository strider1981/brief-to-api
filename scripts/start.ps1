$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (!(Test-Path 'frontend/dist/index.html')) { throw 'Build first: npm.cmd --prefix frontend run build' }
$env:PYTHONPATH = Join-Path (Get-Location) 'backend'
$env:SCARF_ANALYTICS = 'false'
$env:SCARF_NO_ANALYTICS = 'true'
& ./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
