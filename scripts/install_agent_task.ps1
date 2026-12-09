# Registers the research-agent runs (default 01:00, 07:00, 13:00 and 19:00 local time, current user, no admin needed;
# 4 runs a day decided 2026-12-09).
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1
#       powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -At "03:00","09:00","13:00","21:00"
# Remove: schtasks /Delete /TN botterter-agent /F
# Notes:
#  - The task runs only while you are logged on (Claude Code's login lives in your user profile).
#    Locking the screen is fine; signing out is not.
#  - Each run waits (up to agent.busy_wait_minutes in settings.yaml) while you are using Claude Code,
#    then skips, so it does not eat into the Pro usage you need. After a run hits the plan's usage limit,
#    the next 4 hours of scheduled runs skip themselves (state/agent_limit.json).
param(
    [string]$Name = "botterter-agent",
    [string[]]$At = @("01:00", "07:00", "13:00", "19:00")
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$action = New-ScheduledTaskAction -Execute $exe -Argument "agent run --skip-if-busy" -WorkingDirectory $root
$triggers = @($At | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $triggers -Settings $settings `
    -Description "botterter: unattended research agent" -Force | Out-Null
Write-Host "task '$Name' registered (daily at $($At -join ', ')). Reports: reports\daily\  History: .venv\Scripts\botterter.exe agent history"
