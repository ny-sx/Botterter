# Registers the research-agent runs (default 04:00 and 16:00 local time, current user, no admin needed;
# 2 HL runs a day since 2026-12-16 (human decision), alternating with the equity runs at 10:00 and 22:00;
# 4 runs a day 2026-12-09..15).
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1
#       powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -At "03:00","09:00","13:00","21:00"
# Remove: schtasks /Delete /TN botterter-agent /F
# Equity research (moomoo, 2026-12-15): a separate task with its own prompt, 日報 (reports\eq_daily) and Discord channel:
#       powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Domain eq
#   (default 10:00 and 22:00, alternating with the HL runs every 6 hours; runs of both domains share one lock and never overlap)
#   Remove: schtasks /Delete /TN botterter-agent-eq /F
# FX research (MT5 / XM, 2026-12-18): the same with -Domain fx (task botterter-agent-fx, reports\fx_daily, the FX
#   Discord channel), default 07:00 and 19:00, between the HL and equity runs.
#   Remove: schtasks /Delete /TN botterter-agent-fx /F
# GOLD EA research (MT5 / XM KIWAMI, 2026-12-20): -Domain gold (task botterter-agent-gold, reports\fx_gold\daily, the
#   GOLD Discord channel), default 01:00 and 13:00 (the free slots between the other runs).
#   Remove: schtasks /Delete /TN botterter-agent-gold /F
# Notes:
#  - The task runs only while you are logged on (Claude Code's login lives in your user profile).
#    Locking the screen is fine; signing out is not.
#  - Each run waits (up to agent.busy_wait_minutes in settings.yaml) while you are using Claude Code,
#    then skips, so it does not eat into the Pro usage you need. After a run hits the plan's usage limit,
#    the next 4 hours of scheduled runs skip themselves (state/agent_limit.json).
param(
    [ValidateSet("hl", "eq", "fx", "gold")][string]$Domain = "hl",
    [string]$Name = "",
    [string[]]$At = @()
)
if (-not $Name) { $Name = if ($Domain -eq "hl") { "botterter-agent" } else { "botterter-agent-$Domain" } }
if (-not $At) { $At = @{ "hl" = @("04:00", "16:00"); "eq" = @("10:00", "22:00"); "fx" = @("07:00", "19:00");
                         "gold" = @("01:00", "13:00") }[$Domain] }
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$action = New-ScheduledTaskAction -Execute $exe -Argument "agent run --skip-if-busy --domain $Domain" -WorkingDirectory $root
$triggers = @($At | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $triggers -Settings $settings `
    -Description "botterter: unattended research agent ($Domain)" -Force | Out-Null
$reports = @{ "hl" = "reports\daily\"; "eq" = "reports\eq_daily\"; "fx" = "reports\fx_daily\";
              "gold" = "reports\fx_gold\daily\" }[$Domain]
Write-Host "task '$Name' registered (daily at $($At -join ', ')). Reports: $reports  History: .venv\Scripts\botterter.exe agent history --domain $Domain"
