# Registers botterter-gold-live-restart: `botterter fx gold restart-live` (close the real account's MT5 the way its close
# button does and start it again) for the CURRENT user, started on demand by the ops service when an admin presses
# "MT5 wo saikidou" on the GOLD operations panel on Discord (ops/gold_panel.py, human decision 2026-12-24). The ops service
# runs as LocalSystem in session 0 and cannot start a desktop program in this user's session, so the restart runs here,
# like the push after a merge (install_autofix_push_task.ps1). No trigger: it runs only when started, and only while this
# user is logged on. Open positions keep their stop loss and take profit on XM's server meanwhile.
# Run (no admin needed):  powershell -ExecutionPolicy Bypass -File scripts\install_gold_restart_task.ps1
# Test (restarts the real account's MT5):  Start-ScheduledTask botterter-gold-live-restart ; Get-Content state\fx\gold\live_restart.json
# Remove:                 Unregister-ScheduledTask botterter-gold-live-restart -Confirm:$false
param([string]$Name = "botterter-gold-live-restart")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterterw.exe"        # no console window
if (-not (Test-Path $exe)) { $exe = Join-Path $root ".venv\Scripts\botterter.exe" }
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$action = New-ScheduledTaskAction -Execute $exe -Argument "fx gold restart-live" -WorkingDirectory $root
Register-ScheduledTask -TaskName $Name -Action $action -Settings $settings -Principal $principal `
    -Description "botterter: restart the real GOLD account's MT5 (started by botterter-ops from Discord)" -Force | Out-Null
Write-Host "registered $Name (runs as $user when botterter-ops starts it)"
