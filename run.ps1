# PLASTIVORE - the one command.
#
#   .\run.ps1
#
# Sets HF_HUB_OFFLINE so nothing can reach the network, warms the models
# before the server starts listening, runs the validation gate, and serves.
#
# At the venue there is one chance, so there is one command.

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

# Nothing on the shipping path may touch the network. Venue wifi is not a
# dependency, and scripts/preflight.py asserts this.
$env:HF_HUB_OFFLINE = "1"
$env:TRANSFORMERS_OFFLINE = "1"

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    Write-Host ""
    Write-Host "PROBLEM: no interpreter at .venv\Scripts\python.exe" -ForegroundColor Red
    Write-Host "  The virtual environment is missing. Do NOT rebuild it blindly:"
    Write-Host "  torch 2.14.0+cu130 comes from a non-default index and cu130 is"
    Write-Host "  the only CUDA index with a cp314 win_amd64 wheel."
    Write-Host "  See memory/ENVIRONMENT.md for the exact commands."
    Write-Host ""
    exit 1
}

# A 100 W TGP laptop GPU throttles hard on battery: the 7.4 s scan becomes
# roughly 40 s, which looks exactly like a software problem and is not.
$scheme = (powercfg /getactivescheme) -join " "
if ($scheme -notmatch "High performance") {
    Write-Host ""
    Write-Host "NOTE: the active power scheme is not 'High performance'." -ForegroundColor Yellow
    Write-Host "  $scheme"
    Write-Host "  On Windows 11 this is often fine if the Settings power-mode"
    Write-Host "  slider is on 'Best performance'. Check the laptop is on mains."
    Write-Host ""
}

& $python -m plastivore.serve @args
exit $LASTEXITCODE
