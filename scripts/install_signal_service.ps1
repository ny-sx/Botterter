# Registers the signal worker (botterter signals) with NSSM under its OWN low-privilege virtual account
# "NT SERVICE\botterter-signals". This is the only process that executes strategy code (written by the research
# agent). It must NOT run as LocalSystem and must NOT be able to read secrets\.
#
# Access it gets: read+execute on the project, the Python installation the venv is based on, and nssm.exe;
# write on state\, logs\, reports\backtests, data\. secrets\ stays SYSTEM + Administrators only
# (scripts\setup_secrets.ps1); this script verifies that.
#
# A virtual service account cannot read your user profile. nssm (winget) and Python (per-user install) usually
# live there, so nssm.exe is copied to Program Files and the Python folder gets a read/execute grant.
#
# Run from an *elevated* PowerShell in the project root:
#   powershell -ExecutionPolicy Bypass -File .\scripts\install_signal_service.ps1
param(
    [string]$Name = "botterter-signals"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }
$acct = "NT SERVICE\$Name"

# --- nssm.exe in a location the service account can read ---
$nssmSrc = (Get-Command nssm -ErrorAction SilentlyContinue).Source
if (-not $nssmSrc) { throw "nssm not on PATH" }
$item = Get-Item $nssmSrc
if ($item.LinkType -and $item.Target) { $nssmSrc = @($item.Target)[0] }      # winget Links\ are symlinks
$nssmDir = Join-Path $env:ProgramFiles "nssm"
$nssm = Join-Path $nssmDir "nssm.exe"
if (-not (Test-Path $nssm)) {
    New-Item -ItemType Directory -Force $nssmDir | Out-Null
    Copy-Item $nssmSrc $nssm
}
Write-Host "nssm: $nssm"

# --- Python base installation of the venv ---
$cfg = Get-Content (Join-Path $root ".venv\pyvenv.cfg") | Where-Object { $_ -match "^home\s*=" }
$pyHome = ($cfg -split "=", 2)[1].Trim()
if (-not (Test-Path $pyHome)) { throw "Python home not found: $pyHome" }
Write-Host "python home: $pyHome"

# --- service (create or update) ---
$existing = Get-Service -Name $Name -ErrorAction SilentlyContinue
if ($existing) {
    if ($existing.Status -ne "Stopped") { & $nssm stop $Name | Out-Null }
    sc.exe config $Name binPath= "`"$nssm`"" | Out-Null                       # point at the readable nssm copy
    & $nssm set $Name Application $exe | Out-Null
    & $nssm set $Name AppParameters signals | Out-Null
} else {
    & $nssm install $Name $exe signals
    if ($LASTEXITCODE -ne 0) { throw "nssm install failed ($LASTEXITCODE)" }
}
& $nssm set $Name AppDirectory $root | Out-Null
& $nssm set $Name ObjectName $acct | Out-Null       # virtual service account: no password, no admin rights
& $nssm set $Name Start SERVICE_AUTO_START | Out-Null
& $nssm set $Name AppExit Default Restart | Out-Null
& $nssm set $Name AppRestartDelay 15000 | Out-Null
& $nssm set $Name AppStdout (Join-Path $root "logs\signals_service.out.log") | Out-Null
& $nssm set $Name AppStderr (Join-Path $root "logs\signals_service.err.log") | Out-Null
& $nssm set $Name AppRotateFiles 1 | Out-Null
& $nssm set $Name AppRotateBytes 10485760 | Out-Null
& $nssm set $Name AppStopMethodConsole 20000 | Out-Null

# --- file access ---
Write-Host "granting access (the data folder can take a few minutes)..."
icacls $nssmDir /grant "${acct}:(OI)(CI)RX" /C /Q | Out-Null
icacls $pyHome /grant "${acct}:(OI)(CI)RX" /T /C /Q | Out-Null
icacls $root /grant "${acct}:(OI)(CI)RX" /C /Q | Out-Null           # inherited by everything below
foreach ($d in @("state", "logs", "reports\backtests", "data")) {
    $p = Join-Path $root $d
    if (-not (Test-Path $p)) { New-Item -ItemType Directory -Force $p | Out-Null }
    icacls $p /grant "${acct}:(OI)(CI)M" /C /Q | Out-Null
}
# (no /T and no inheritance changes: icacls propagates these to children that inherit, and secrets\ has
#  inheritance disabled by setup_secrets.ps1, so it stays closed)
# signal output folders: writable only by this account (ops trades the weights in them)
& (Join-Path $PSScriptRoot "lock_signal_dirs.ps1") -Root $root -Service $Name

# secrets\ must stay closed to this account (inheritance is disabled there by setup_secrets.ps1)
$sec = Join-Path $root "secrets"
if (Test-Path $sec) {
    $open = (Get-Acl $sec).Access | Where-Object {
        $_.IdentityReference -like "*$Name*" -or $_.IdentityReference -match "Users|Everyone|Authenticated" }
    if ($open) {
        & $nssm stop $Name 2>$null | Out-Null
        throw "secrets\ is readable by non-admin identities ($($open.IdentityReference -join ', ')). Run scripts\setup_secrets.ps1 first."
    }
}

# --- start and verify ---
& $nssm start $Name
Start-Sleep -Seconds 10
$svc = Get-Service -Name $Name
if ($svc.Status -ne "Running") {
    Write-Host "FAILED: service is $($svc.Status). Last error output:" -ForegroundColor Red
    $err = Join-Path $root "logs\signals_service.err.log"
    if (Test-Path $err) { Get-Content $err -Tail 30 }
    exit 1
}
Write-Host "OK: '$Name' is running as $acct." -ForegroundColor Green
Write-Host "Next: nssm restart botterter-ops   (it no longer runs strategy code and waits for state\signals\*.json)"
