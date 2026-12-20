# Registers botterter-autofix-push: `botterter autofix-push` (= git push origin main, never forced) for the CURRENT
# user, started on demand by the ops service after a Merge click on Discord (ops/post_merge.py). The ops service runs
# as LocalSystem and has no GitHub login; Git Credential Manager keeps it in this user's profile, so the push runs
# here. No trigger: it runs only when started. Interactive: it runs only while this user is logged on (the operating
# PC logs on automatically). Check first that `git push origin main` works from a normal shell without a prompt.
# Run (no admin needed):  powershell -ExecutionPolicy Bypass -File scripts\install_autofix_push_task.ps1
# Test:                   Start-ScheduledTask botterter-autofix-push ; Get-Content state\autofix\push.json
# Remove:                 Unregister-ScheduledTask botterter-autofix-push -Confirm:$false
param([string]$Name = "botterter-autofix-push")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }

$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$log = Join-Path $root "logs\autofix_push.log"
$action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $root `
    -Argument "-NoProfile -WindowStyle Hidden -Command & '$exe' autofix-push *>> '$log'"
Register-ScheduledTask -TaskName $Name -Action $action -Settings $settings -Principal $principal `
    -Description "botterter: git push origin main after an auto-fix merge on Discord (started by botterter-ops)" `
    -Force | Out-Null
Write-Host "registered $Name (runs as $user when botterter-ops starts it)"
