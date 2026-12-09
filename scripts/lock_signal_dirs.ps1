# Closes state\signals and state\revalidation to everything except the signal worker. Run as Administrator.
#
# Why: the ops service trades a signal file's weights when its code hash and params equal what the human
# approved. The weights themselves are not signed, so whoever can write state\signals\*.json can make ops
# trade arbitrary weights under an approved strategy. Only the signal worker (NT SERVICE\botterter-signals)
# should be able to write there; the research agent and the interactive user (Authenticated Users) only read.
#
#   powershell -ExecutionPolicy Bypass -File C:\claude\botterter\scripts\lock_signal_dirs.ps1
param([string]$Root = (Split-Path -Parent $PSScriptRoot), [string]$Service = "botterter-signals")
$ErrorActionPreference = "Stop"

$me = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this from an elevated (Administrator) PowerShell."
}
$acct = "NT SERVICE\$Service"

foreach ($d in @("state\signals", "state\revalidation")) {
    $p = Join-Path $Root $d
    if (-not (Test-Path $p)) { New-Item -ItemType Directory -Force $p | Out-Null }
    # owner = Administrators, so the (non-elevated) user who created the folder cannot rewrite its ACL
    icacls $p /setowner "*S-1-5-32-544" /T /C /Q | Out-Null
    # explicit ACL, no inheritance from state\ (which grants Authenticated Users Modify)
    icacls $p /inheritance:r /grant:r `
        "*S-1-5-18:(OI)(CI)F" `
        "*S-1-5-32-544:(OI)(CI)F" `
        "${acct}:(OI)(CI)M" `
        "*S-1-5-32-545:(OI)(CI)RX" /C /Q | Out-Null
    # existing files: drop their own ACEs and inherit the folder's
    Get-ChildItem $p -Force | ForEach-Object { icacls $_.FullName /reset /C /Q | Out-Null }
    Write-Host "== $d"
    icacls $p
}

# verify: no write/modify/full ACE for broad groups
$bad = foreach ($d in @("state\signals", "state\revalidation")) {
    (Get-Acl (Join-Path $Root $d)).Access | Where-Object {
        $_.IdentityReference -match "Authenticated Users|Everyone|\\Users$|INTERACTIVE" -and
        ($_.FileSystemRights -band [Security.AccessControl.FileSystemRights]::WriteData) }
}
if ($bad) { throw "still writable by: $($bad.IdentityReference -join ', ')" }
Write-Host "OK: only $acct, SYSTEM and Administrators can write the signal folders." -ForegroundColor Green
