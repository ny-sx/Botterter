# Registers a Windows scheduled task that updates the Binance bulk history once a day (current user, no admin needed).
# `botterter bulk` is idempotent: it only fetches days/months not stored yet (state/bulk_manifest.sqlite).
# Binance publishes day D's archives a few hours after midnight UTC, so the default runs at 12:00 local (03:00 UTC).
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_bulk_task.ps1
# Remove: schtasks /Delete /TN botterter-bulk /F
param(
    [string]$Name = "botterter-bulk",
    [string]$At = "12:00"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$action = New-ScheduledTaskAction -Execute $exe -Argument "bulk" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $At
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 3) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -Description "botterter: daily Binance bulk history update (data.binance.vision)" -Force | Out-Null
Write-Host "task '$Name' registered (daily at $At). Check: Get-ScheduledTaskInfo $Name ; logs\bulk.log"
