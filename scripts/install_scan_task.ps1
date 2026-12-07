# Registers a Windows scheduled task that runs the scanners every 15 minutes (current user, no admin needed).
# Run:  powershell -ExecutionPolicy Bypass -File scripts\install_scan_task.ps1
# Remove: schtasks /Delete /TN botterter-scan /F
param(
    [string]$Name = "botterter-scan",
    [int]$Minutes = 15
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$action = New-ScheduledTaskAction -Execute $exe -Argument "scan" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $Minutes)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName $Name -Action $action -Trigger $trigger -Settings $settings `
    -Description "botterter: run edge scanners every $Minutes minutes" -Force | Out-Null
Write-Host "task '$Name' registered (every $Minutes min). Check: Get-ScheduledTaskInfo $Name ; logs\scan.log"
