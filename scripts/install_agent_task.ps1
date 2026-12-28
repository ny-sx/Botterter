# Registers the research-agent runs (default 04:00 local time, current user, no admin needed;
# since 2026-12-21 (human decision) HL, equity and FX run once a day (04:00, 10:00, 07:00) and GOLD three times
# (01:00, 13:00, 19:00); 2 HL runs a day 2026-12-16..20, 4 runs a day 2026-12-09..15).
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1
#       powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -At "03:00","09:00","13:00","21:00"
# Remove: schtasks /Delete /TN botterter-agent /F
# Equity research (moomoo, 2026-12-15): a separate task with its own prompt, 日報 (reports\eq_daily) and Discord channel:
#       powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Domain eq
#   (default 10:00; runs of every domain share one lock and never overlap: a run that finds it held skips, so keep 3 h apart)
#   Remove: schtasks /Delete /TN botterter-agent-eq /F
# FX research (MT5 / XM, 2026-12-18): the same with -Domain fx (task botterter-agent-fx, reports\fx_daily, the FX
#   Discord channel), default 07:00, between the HL and equity runs.
#   Remove: schtasks /Delete /TN botterter-agent-fx /F
# GOLD EA research (MT5 / XM KIWAMI, 2026-12-20): -Domain gold (task botterter-agent-gold, reports\fx_gold\daily, the
#   GOLD Discord channel), default 01:00, 13:00 and 19:00 (human decision 2026-12-21: GOLD three times a day).
#   Remove: schtasks /Delete /TN botterter-agent-gold /F
# Nikkei 225 research (2026-12-27): -Domain jp225 (task botterter-agent-jp225, reports\jp225\daily), default 08:30.
#   Remove: schtasks /Delete /TN botterter-agent-jp225 /F
# Major currencies research (2026-12-28): -Domain majors (task botterter-agent-majors, reports\majors\daily), default 10:30.
#   Remove: schtasks /Delete /TN botterter-agent-majors /F
# Notes:
#  - The task runs only while you are logged on (Claude Code's login lives in your user profile).
#    Locking the screen is fine; signing out is not.
#  - Each run waits (up to agent.busy_wait_minutes in settings.yaml) while you are using Claude Code,
#    then skips, so it does not eat into the Pro usage you need. After a run hits the plan's usage limit,
#    the next 4 hours of scheduled runs skip themselves (state/agent_limit.json).
param(
    [ValidateSet("hl", "eq", "fx", "gold", "jp225", "majors")][string]$Domain = "hl",
    [string]$Name = "",
    [string[]]$At = @()
)
if (-not $Name) { $Name = if ($Domain -eq "hl") { "botterter-agent" } else { "botterter-agent-$Domain" } }
if (-not $At) { $At = @{ "hl" = @("04:00"); "eq" = @("10:00"); "fx" = @("07:00");
                         "gold" = @("01:00", "13:00", "19:00"); "jp225" = @("08:30"); "majors" = @("10:30") }[$Domain] }
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

# botterterw.exe: no console window during a run (2026-12-24; output: logs\agent_run.console.log)
$exew = Join-Path $root ".venv\Scripts\botterterw.exe"
if (Test-Path $exew) { $exe = $exew }
$action = New-ScheduledTaskAction -Execute $exe -Argument "agent run --skip-if-busy --domain $Domain" -WorkingDirectory $root
$triggers = @($At | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ })
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $triggers -Settings $settings `
    -Description "botterter: unattended research agent ($Domain)" -Force | Out-Null
$reports = @{ "hl" = "reports\daily\"; "eq" = "reports\eq_daily\"; "fx" = "reports\fx_daily\";
              "gold" = "reports\fx_gold\daily\"; "jp225" = "reports\jp225\daily\"; "majors" = "reports\majors\daily\" }[$Domain]
Write-Host "task '$Name' registered (daily at $($At -join ', ')). Reports: $reports  History: .venv\Scripts\botterter.exe agent history --domain $Domain"
