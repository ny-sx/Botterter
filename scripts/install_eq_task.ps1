# Registers a Windows scheduled task that updates the moomoo (US equities) data once a day (current user, no admin).
# Needs OpenD running and logged in (the human keeps it running). `botterter eq update` is incremental: it refetches
# the last 5 days of each selected symbol, refreshes the universe weekly and USD/JPY daily.
# The US regular session closes at 16:00 ET = 06:00 JST (05:00 during US daylight saving), so the default runs at 07:30
# (daily bars and SEC filings come first: post-market strategies trade at 19:00 ET = 09:00 JST / 08:00 JST in summer).
# A second task refreshes only the SEC filings at 20:40 JST (06:40 ET / 07:40 ET in summer): pre-market earnings
# releases reach the pre / open execution points (08:00 / 09:31 ET) the same morning.
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_eq_task.ps1
# Remove: schtasks /Delete /TN botterter-eq /F ; schtasks /Delete /TN botterter-eq-fund /F
param(
    [string]$Name = "botterter-eq",
    [string]$At = "07:30",
    [string]$FundAt = "20:40"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$action = New-ScheduledTaskAction -Execute $exe -Argument "eq update" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -Description "botterter: daily moomoo US equity data update (needs OpenD)" -Force | Out-Null
$fa = New-ScheduledTaskAction -Execute $exe -Argument "eq fundamentals" -WorkingDirectory $root
$ft = New-ScheduledTaskTrigger -Daily -At $FundAt
$fs = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 45) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "$Name-fund" -Action $fa -Trigger $ft -Settings $fs `
    -Description "botterter: SEC filings refresh before the US pre-market (no OpenD needed)" -Force | Out-Null
Write-Host "tasks '$Name' (daily at $At) and '$Name-fund' (daily at $FundAt) registered. Check: Get-ScheduledTaskInfo $Name ; logs\eq.log ; botterter eq status"
