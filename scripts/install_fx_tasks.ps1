# Registers the MT5 (XM) domain's scheduled tasks for the CURRENT user (no admin): one bridge per terminal in
# config/fx.yaml, the collector, and the daily Dukascopy download + rule sweep. The bridges and the collector start at logon and are
# re-started within 5 minutes if they die (a 5-minute repetition with "ignore new instance"). They run in the
# interactive session on purpose: the MT5 terminal is a desktop application the bridge starts and talks to.
# Before: install the terminals (portable, one folder per account, paths in config/fx.yaml), log each one in by hand
# with "save password", enable algorithmic trading, set Max bars in chart = Unlimited, and
#   .venv\Scripts\python.exe -m pip install -e .[mt5]
# The operating PC must log this user on automatically after a restart and never sleep (24/5).
# Run:    powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1
# Remove: Get-ScheduledTask botterter-fx-* | Unregister-ScheduledTask -Confirm:$false
# -Engine also registers the multi-strategy engine (stage 3, DEMO only: `botterter fx engine`, config/fx.yaml engine).
#   Test it first by hand: botterter fx engine --once ; botterter fx engine-status
# -Lab also registers the demo lab's engine (`botterter fx engine --lane lab`, config/fx.yaml lab; fx/lab.py) on its
#   own demo account. Test it first: botterter fx engine --lane lab --once ; botterter fx engine-status --lane lab
# A bridge whose terminal64.exe is not installed yet is skipped with a warning (run this script again afterwards).
param([string]$DukaAt = "09:30", [switch]$Engine, [switch]$Lab)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }
& $py -c "import MetaTrader5" 2>$null
if ($LASTEXITCODE -ne 0) { throw "MetaTrader5 is not installed: $py -m pip install -e .[mt5]" }
# one line per bridge: name|terminal path
$bridges = & $py -c "from botterter.fx.settings import load_fx_settings; print('\n'.join(n + '|' + b['terminal'] for n, b in load_fx_settings()['bridges'].items()))"
$labBridge = (& $py -c "from botterter.fx.settings import load_fx_settings; print(load_fx_settings()['lab']['bridge'] or '')").Trim()

$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$keepalive = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -StartWhenAvailable

function Register-Resident([string]$TaskName, [string]$Arguments, [string]$Description) {
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $root `
        -Argument "-NoProfile -WindowStyle Hidden -Command & '$exe' $Arguments"
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    # the 5-minute repetition restarts a process that died (an instance that still runs is left alone)
    $trigger.Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $keepalive `
        -Principal $principal -Description $Description -Force | Out-Null
    Write-Host "registered $TaskName"
}

$installed = @()
foreach ($line in $bridges) {
    $n, $term = $line.Trim().Split("|", 2)
    if (-not (Test-Path $term)) {
        Write-Warning "bridge $n skipped: $term is not installed yet (install and log in the terminal, then run this script again)"
        continue
    }
    $installed += $n
    Register-Resident "botterter-fx-bridge-$n" "fx bridge $n" "botterter: MT5 bridge $n (127.0.0.1, see config/fx.yaml)"
}
Register-Resident "botterter-fx-collect" "fx collect" "botterter: MT5 quotes / bars / specs -> data lake"
if ($Engine) {
    if (-not (Test-Path (Join-Path $root "config\fx_risk_limits.yaml"))) { throw "config/fx_risk_limits.yaml is missing" }
    Register-Resident "botterter-fx-engine" "fx engine" "botterter: FX multi-strategy engine on the DEMO account (config/fx.yaml engine)"
}
if ($Lab) {
    if (-not $labBridge) { throw "config/fx.yaml lab.bridge is not set" }
    if ($installed -notcontains $labBridge) { throw "the lab's terminal ($labBridge) is not installed yet: create the demo account, install and log in its terminal first" }
    Register-Resident "botterter-fx-engine-lab" "fx engine --lane lab" "botterter: FX demo lab engine on its own DEMO account (config/fx.yaml lab)"
}

$da = New-ScheduledTaskAction -Execute $exe -Argument "fx duka --budget-min 180" -WorkingDirectory $root
# then the rule sweep on the new history (stage 2, reports/fx_factors.md; the actions run one after the other)
$sw = New-ScheduledTaskAction -Execute $exe -Argument "fx sweep" -WorkingDirectory $root
$dt = New-ScheduledTaskTrigger -Daily -At $DukaAt
$ds = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
Register-ScheduledTask -TaskName "botterter-fx-duka" -Action @($da, $sw) -Trigger $dt -Settings $ds `
    -Description "botterter: Dukascopy history for the MT5 domain (resumable), then the FX rule sweep" -Force | Out-Null
Write-Host "registered botterter-fx-duka (daily at ${DukaAt}: Dukascopy download, then fx sweep)"
Write-Host "Start now without logging off:  Get-ScheduledTask botterter-fx-* | Start-ScheduledTask ; then: botterter fx status"
