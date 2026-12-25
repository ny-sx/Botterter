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

# nssm.exe from Program Files (2026-12-25): winget's copy is in the user's profile, where any program of the user can
# replace the file that Windows starts as LocalSystem. The same copy as scripts\install_signal_service.ps1 uses
$nssmDir = Join-Path $env:ProgramFiles "nssm"
$nssm = Join-Path $nssmDir "nssm.exe"
if (-not (Test-Path $nssm)) {
    $src = (Get-Command nssm -ErrorAction SilentlyContinue).Source
    if (-not $src) { throw "nssm not on PATH" }
    $item = Get-Item $src
    if ($item.LinkType -and $item.Target) { $src = @($item.Target)[0] }       # winget Links\ are symlinks
    New-Item -ItemType Directory -Force $nssmDir | Out-Null
    Copy-Item $src $nssm
}

# create, or point the existing service at that copy
if (Get-Service -Name $Name -ErrorAction SilentlyContinue) {
    Stop-Service -Name $Name
    sc.exe config $Name binPath= "`"$nssm`"" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "sc config failed ($LASTEXITCODE)" }
    & $nssm set $Name Application $exe
    & $nssm set $Name AppParameters ops
} else {
    & $nssm install $Name $exe ops
    if ($LASTEXITCODE -ne 0) { throw "nssm install failed ($LASTEXITCODE)" }
}
& $nssm set $Name AppDirectory $root
& $nssm set $Name Start SERVICE_AUTO_START
& $nssm set $Name AppExit Default Restart
& $nssm set $Name AppRestartDelay 15000
& $nssm set $Name AppStdout (Join-Path $root "logs\ops_service.out.log")
& $nssm set $Name AppStderr (Join-Path $root "logs\ops_service.err.log")
& $nssm set $Name AppRotateFiles 1
& $nssm set $Name AppRotateBytes 10485760
& $nssm set $Name AppStopMethodConsole 20000
& $nssm start $Name
Write-Host "service '$Name' runs from $nssm. Check Discord #alerts for the 'online' message, and logs\ops.log"
