$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
function Install-NodeDependencies {
    param([string]$Directory, [string]$Label)
    $arguments = @('ci', '--no-audit', '--no-fund')
    if ($Directory) { $arguments = @('--prefix', $Directory) + $arguments }
    for ($attempt = 1; $attempt -le 3; $attempt++) {
        & npm.cmd @arguments
        if ($LASTEXITCODE -eq 0) { return }
        if ($attempt -lt 3) {
            Write-Host "$Label installation failed. Close programs using node_modules; retrying in 5 seconds ($attempt/3)..."
            Start-Sleep -Seconds 5
        }
    }
    throw "$Label dependency installation failed. For EBUSY errors, stop this project's Node processes and close programs using node_modules, then rerun setup."
}
if (!(Test-Path '.venv/Scripts/python.exe')) { python -m venv .venv }
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed' }
Install-NodeDependencies -Label 'Tooling'
Install-NodeDependencies -Directory 'frontend' -Label 'Frontend'
npm.cmd --prefix frontend run build
if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed' }
Write-Host 'Ready. Run: .\scripts\start.ps1'

