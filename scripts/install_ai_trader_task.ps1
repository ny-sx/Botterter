# Registers the AI trader on paper (2026-12-29, wiki/fx_gold/prereg_20261229_ai_trader.md): every hour at :45 from
# 08:45 to 01:45 Tokyo time, current user, no admin needed. It sends no order. The program itself leaves out the
# weekend (Saturday 12:45: it rewrites its notes) and the days before count_from (config\ai_trader.yaml).
# Run:    powershell -ExecutionPolicy Bypass -File scripts\install_ai_trader_task.ps1
# Remove: schtasks /Delete /TN botterter-ai-trader /F
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterterw.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }
$action = New-ScheduledTaskAction -Execute $exe -Argument "aitrader run" -WorkingDirectory $root
$first = Get-Date -Year 2026 -Month 12 -Day 31 -Hour 8 -Minute 45 -Second 0      # after the trial that ran by hand
$trigger = New-ScheduledTaskTrigger -Daily -At $first
$trigger.Repetition = (New-ScheduledTaskTrigger -Once -At $first -RepetitionInterval (New-TimeSpan -Hours 1) `
    -RepetitionDuration (New-TimeSpan -Hours 17 -Minutes 5)).Repetition
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 20) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "botterter-ai-trader" -Action $action -Trigger $trigger -Settings $settings `
    -Description "botterter: the AI trader on paper (no orders)" -Force | Out-Null
Write-Host "task 'botterter-ai-trader' registered (hourly 08:45 - 01:45). State: .venv\Scripts\botterter.exe aitrader status"
