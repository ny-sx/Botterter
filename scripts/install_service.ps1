# Registers the collector as a Windows service with NSSM (auto-start at boot, auto-restart on crash).
# Run from an *elevated* PowerShell:  powershell -ExecutionPolicy Bypass -File scripts\install_service.ps1
# Requires NSSM:  winget install NSSM.NSSM   (or download from nssm.cc and put nssm.exe on PATH)
param(
    [string]$Name = "botterter-collector"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe (create the venv first)" }
if (-not (Get-Command nssm -ErrorAction SilentlyContinue)) { throw "nssm not on PATH (winget install NSSM.NSSM)" }

nssm install $Name $exe collect
nssm set $Name AppDirectory $root
nssm set $Name Start SERVICE_AUTO_START
nssm set $Name AppExit Default Restart
nssm set $Name AppRestartDelay 10000
nssm set $Name AppStdout (Join-Path $root "logs\service.out.log")
nssm set $Name AppStderr (Join-Path $root "logs\service.err.log")
nssm set $Name AppRotateFiles 1
nssm set $Name AppRotateBytes 10485760
# give the collector time to flush buffers on stop
nssm set $Name AppStopMethodConsole 30000
nssm start $Name
Write-Host "service '$Name' installed and started. Check: .venv\Scripts\botterter.exe status"
