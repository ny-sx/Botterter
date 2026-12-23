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
# -Gold registers the GOLD EA lane (2026-12-20, wiki/markets/gold_ea.md): the forward terminal's bridge (role ea_host,
#   read-only for botterter: the host EA trades there) and botterter-fx-gold-worker every 15 minutes (`fx gold worker`:
#   tester journal scan, gate jobs in the tester terminal, the forward host, the daily forward evaluation). Without
#   -Gold, ea_host bridges are skipped. Test it first by hand: botterter fx gold probe ; botterter fx gold worker
# A bridge whose terminal64.exe is not installed yet is skipped with a warning (run this script again afterwards).
# A task a human disabled stays disabled when this script runs again (2026-12-20: re-running it must not wake the
# KIWAMI collector's bridge stopped on 2026-12-19). To use such a task again: Enable-ScheduledTask <name>.
# A bridge with `collect: false` that is neither engine.bridge nor lab.bridge and has no role gets no task (2026-12-20):
# its bridge would start a terminal nothing reads (the KIWAMI terminal stopped on 2026-12-19 came back with every
# re-run before). ea_host bridges follow -Gold (above).
# The resident tasks start .venv\Scripts\botterterw.exe (no console, no PowerShell wrapper; since 2026-12-20, after
# `pip install -e .`): output that is not logged (a crash's traceback) goes to logs\<command>.err.log. Without
# botterterw.exe they keep the PowerShell wrapper. Re-run this script after `pip install -e .` to switch.
# The bridges are the exception (2026-12-23): a terminal that a console-less process (botterterw / pythonw) started
# from a scheduled task crashed at startup (exception 0x80000004, Windows Application log), so the bridge never
# connected after its terminal closed; started from a console process it ran. A bridge task therefore starts
# conhost.exe --headless .venv\Scripts\botterter.exe fx bridge <name>: a console without a window. A crash traceback
# of a bridge is then not in an err.log (its own log, logs\fx_bridge_<name>.log, still has every logged error).
param([string]$DukaAt = "09:30", [switch]$Engine, [switch]$Lab, [switch]$Gold)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root ".venv\Scripts\botterter.exe"
$exew = Join-Path $root ".venv\Scripts\botterterw.exe"
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $exe)) { throw "not found: $exe" }
if (-not (Test-Path $exew)) { Write-Warning "not found: $exew (run: $py -m pip install -e .); the resident tasks keep the PowerShell wrapper" }
& $py -c "import MetaTrader5" 2>$null
if ($LASTEXITCODE -ne 0) { throw "MetaTrader5 is not installed: $py -m pip install -e .[mt5]" }
# one line per bridge: name|terminal path|role
$bridges = & $py -c "from botterter.fx.settings import load_fx_settings; print('\n'.join(n + '|' + b['terminal'] + '|' + (b.get('role') or '') for n, b in load_fx_settings()['bridges'].items()))"
$labBridge = (& $py -c "from botterter.fx.settings import load_fx_settings; print(load_fx_settings()['lab']['bridge'] or '')").Trim()
# bridges nothing uses: collect false, not the engine's, not the lab's, no role (one name per line)
$unused = @(& $py -c "from botterter.fx.settings import load_fx_settings as L; c = L(); u = {c['engine']['bridge'], c['lab']['bridge']}; print('\n'.join(n for n, b in c['bridges'].items() if not b.get('collect', True) and n not in u and not b.get('role')))" |
    ForEach-Object { $_.Trim() } | Where-Object { $_ })

$user = "$env:USERDOMAIN\$env:USERNAME"
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$keepalive = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries -StartWhenAvailable

function Test-Disabled([string]$TaskName) {
    $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    return ($null -ne $t -and $t.State -eq "Disabled")
}

function Restore-Disabled([string]$TaskName, [bool]$WasDisabled) {
    if ($WasDisabled) {
        Disable-ScheduledTask -TaskName $TaskName | Out-Null
        Write-Host "  $TaskName kept disabled (a human disabled it: Enable-ScheduledTask $TaskName to use it again)"
    }
}

function Register-Resident([string]$TaskName, [string]$Arguments, [string]$Description, [switch]$Console) {
    $wasDisabled = Test-Disabled $TaskName
    if ($Console) {
        # a console without a window: a terminal started by a console-less process crashed (2026-12-23, see above)
        $action = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless `"$exe`" $Arguments" -WorkingDirectory $root
    } elseif (Test-Path $exew) {
        $action = New-ScheduledTaskAction -Execute $exew -Argument $Arguments -WorkingDirectory $root
    } else {
        $action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $root `
            -Argument "-NoProfile -WindowStyle Hidden -Command & '$exe' $Arguments"
    }
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    # the 5-minute repetition restarts a process that died (an instance that still runs is left alone)
    $trigger.Repetition = (New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)).Repetition
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $keepalive `
        -Principal $principal -Description $Description -Force | Out-Null
    Write-Host "registered $TaskName"
    Restore-Disabled $TaskName $wasDisabled
}

$installed = @()
foreach ($line in $bridges) {
    $n, $term, $role = $line.Trim().Split("|", 3)
    if ($role -eq "ea_host" -and -not $Gold) {
        Write-Host "bridge $n skipped (role ea_host: the GOLD EA lane, use -Gold)"
        continue
    }
    if ($unused -contains $n) {
        Write-Host "bridge $n skipped: collect false and neither the engine's nor the lab's bridge (no terminal is started for it)"
        $old = Get-ScheduledTask -TaskName "botterter-fx-bridge-$n" -ErrorAction SilentlyContinue
        if ($old -and $old.State -ne "Disabled") { Write-Warning "task botterter-fx-bridge-$n still exists and is enabled: disable or remove it by hand if its terminal should stay closed" }
        continue
    }
    if (-not (Test-Path $term)) {
        Write-Warning "bridge $n skipped: $term is not installed yet (install and log in the terminal, then run this script again)"
        continue
    }
    $installed += $n
    Register-Resident "botterter-fx-bridge-$n" "fx bridge $n" "botterter: MT5 bridge $n (127.0.0.1, see config/fx.yaml)" -Console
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

if ($Gold) {
    $fwd = (& $py -c "from botterter.fx.gold.settings import load_gold_settings; print(load_gold_settings()['forward_bridge'] or '')").Trim()
    if (-not $fwd) { throw "config/fx.yaml gold.forward_bridge is not set" }
    if ($installed -notcontains $fwd) { throw "the GOLD forward terminal ($fwd) is not installed yet: open the KIWAMI demo account, install and log in its terminal first" }
    if (-not (Test-Path (Join-Path $root "config\fx_gold_risk_limits.yaml"))) { throw "config/fx_gold_risk_limits.yaml is missing" }
    # every 15 minutes, interactive (it starts the tester terminal, a desktop application); one at a time
    $ga = New-ScheduledTaskAction -Execute $exe -Argument "fx gold worker" -WorkingDirectory $root
    $gt = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 15)
    $gs = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 4) `
        -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
    $wasDisabled = Test-Disabled "botterter-fx-gold-worker"
    Register-ScheduledTask -TaskName "botterter-fx-gold-worker" -Action $ga -Trigger $gt -Settings $gs `
        -Principal $principal -Description "botterter: GOLD EA lane worker (tester gate jobs, forward host, evaluation)" -Force | Out-Null
    Write-Host "registered botterter-fx-gold-worker (every 15 min)"
    Restore-Disabled "botterter-fx-gold-worker" $wasDisabled
}

$da = New-ScheduledTaskAction -Execute $exe -Argument "fx duka --budget-min 180" -WorkingDirectory $root
# then the rule sweep on the new history (stage 2, reports/fx_factors.md; the actions run one after the other)
$sw = New-ScheduledTaskAction -Execute $exe -Argument "fx sweep" -WorkingDirectory $root
$dt = New-ScheduledTaskTrigger -Daily -At $DukaAt
$ds = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 6) `
    -StartWhenAvailable -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries
$wasDisabled = Test-Disabled "botterter-fx-duka"
Register-ScheduledTask -TaskName "botterter-fx-duka" -Action @($da, $sw) -Trigger $dt -Settings $ds `
    -Description "botterter: Dukascopy history for the MT5 domain (resumable), then the FX rule sweep" -Force | Out-Null
Write-Host "registered botterter-fx-duka (daily at ${DukaAt}: Dukascopy download, then fx sweep)"
Restore-Disabled "botterter-fx-duka" $wasDisabled
Write-Host "Start now without logging off:  Get-ScheduledTask botterter-fx-* | Where-Object State -ne Disabled | Start-ScheduledTask ; then: botterter fx status"
