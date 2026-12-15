# Registers a Windows scheduled task that updates the moomoo (US equities) data once a day (current user, no admin).
# Needs OpenD running and logged in (the human keeps it running). `botterter eq update` is incremental: it refetches
# the last 5 days of each selected symbol, refreshes the universe weekly and USD/JPY daily.
# The US regular session closes at 16:00 ET = 06:00 JST (05:00 during US daylight saving), so the default runs at 07:30.
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_eq_task.ps1
# Remove: schtasks /Delete /TN botterter-eq /F
param(
    [string]$Name = "botterter-eq",
    [string]$At = "07:30"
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
Write-Host "task '$Name' registered (daily at $At). Check: Get-ScheduledTaskInfo $Name ; logs\eq.log ; botterter eq status"
