# Registers the ops service (paper runtime + monitors + Discord) with NSSM. Runs as LocalSystem so it can
# read secrets\ (which the research agent cannot).
# Run from an *elevated* PowerShell:  powershell -ExecutionPolicy Bypass -File scripts\install_ops_service.ps1
param(
    [string]$Name = "botterter-ops"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }
if (-not (Get-Command nssm -ErrorAction SilentlyContinue)) { throw "nssm not on PATH" }

nssm install $Name $exe ops
nssm set $Name AppDirectory $root
nssm set $Name Start SERVICE_AUTO_START
nssm set $Name AppExit Default Restart
nssm set $Name AppRestartDelay 15000
nssm set $Name AppStdout (Join-Path $root "logs\ops_service.out.log")
nssm set $Name AppStderr (Join-Path $root "logs\ops_service.err.log")
nssm set $Name AppRotateFiles 1
nssm set $Name AppRotateBytes 10485760
nssm set $Name AppStopMethodConsole 20000
nssm start $Name
Write-Host "service '$Name' installed and started. Check Discord #alerts for the 'online' message, and logs\ops.log"
