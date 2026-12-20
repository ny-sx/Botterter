# Memory watch for the operating PC (2026-12-20). Measurement only: it starts, stops and changes nothing.
# Every -IntervalSec seconds it appends to logs\mem_watch_<yyyyMMdd_HHmm>.csv one row per process of interest (python,
# pythonw, botterter, botterterw, terminal64, OpenD, powershell, pwsh, claude, node, plus the -Top processes by private
# bytes, whatever they are) and one row for the whole system (commit, commit limit, commit peak, free memory).
#
# Run from an ELEVATED PowerShell: without it the command lines of the services (collect, signals, ops run as other
# accounts) are hidden and their processes cannot be labelled.
#   powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1                  # until Ctrl+C
#   powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Hours 24        # a 24-hour baseline
#   powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Summarize logs\mem_watch_20261221_0900.csv
#
# Columns: ts (UTC), kind (proc | system), pid, ppid, name, label, ws_mb (working set = physical memory in use),
# private_mb (private bytes = commit, what counts against RAM + page file), peak_ws_mb; system rows: commit_mb,
# commit_limit_mb (RAM + page file: at the limit allocations fail), commit_peak_mb (since boot), avail_mb (free
# physical memory). The system figures come from psapi GetPerformanceInfo (the WMI performance classes hung for
# minutes on the development PC, and Get-Counter paths are translated on a Japanese Windows).
# label: "botterter <subcommand ...>" for botterter processes (the launcher botterter.exe, the venv's python.exe and
# the real python.exe all carry it: -Summarize adds them up per label), "ps-wrapper: botterter ..." for the PowerShell
# wrapper of a scheduled task, "terminal64 <folder>" for an MT5 terminal, otherwise the process name.
param([int]$IntervalSec = 300, [double]$Hours = 0, [int]$Top = 15, [string]$OutDir = "", [string]$Summarize = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$names = @("python", "pythonw", "botterter", "botterterw", "terminal64", "OpenD", "powershell", "pwsh", "claude", "node")
$botterterRe = '(?i)(?:botterterw?(?:\.exe)?["'']?|-m\s+botterter(?:\.cli)?)\s+(.+)$'
if (-not ([System.Management.Automation.PSTypeName]'BtPerfInfo').Type) {
    Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
public static class BtPerfInfo {
    [StructLayout(LayoutKind.Sequential)]
    public struct PI {
        public uint cb;
        public UIntPtr CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable, SystemCache,
                       KernelTotal, KernelPaged, KernelNonpaged, PageSize;
        public uint HandleCount, ProcessCount, ThreadCount;
    }
    [DllImport("psapi.dll", SetLastError = true)]
    static extern bool GetPerformanceInfo(out PI pi, uint cb);
    // commit, commit limit, commit peak, physical available, physical total: bytes
    public static double[] Get() {
        PI pi;
        if (!GetPerformanceInfo(out pi, (uint)Marshal.SizeOf(typeof(PI)))) { return null; }
        double ps = (double)pi.PageSize.ToUInt64();
        return new double[] { pi.CommitTotal.ToUInt64() * ps, pi.CommitLimit.ToUInt64() * ps,
                              pi.CommitPeak.ToUInt64() * ps, pi.PhysicalAvailable.ToUInt64() * ps,
                              pi.PhysicalTotal.ToUInt64() * ps };
    }
}
"@
}

function Get-Median([double[]]$x) {
    $s = @($x | Sort-Object)
    $k = $s.Count
    if ($k -eq 0) { return $null }
    if ($k % 2) { return $s[[int](($k - 1) / 2)] }
    return ($s[[int]($k / 2) - 1] + $s[[int]($k / 2)]) / 2
}

function Get-Label($p, $cim) {
    $n = $p.ProcessName
    $cl = ""
    if ($cim -and $cim.CommandLine) { $cl = [string]$cim.CommandLine }
    if ($n -match '^(python|pythonw|botterter|botterterw|powershell|pwsh)$' -and $cl -match $botterterRe) {
        $tok = @((($Matches[1] -replace '["'']', '').Trim() -split '\s+') | Select-Object -First 4)
        $lab = "botterter " + ($tok -join " ")
        if ($n -match '^(powershell|pwsh)$') { return "ps-wrapper: $lab" }
        return $lab
    }
    if ($n -eq "terminal64" -and $cim -and $cim.ExecutablePath) {
        return "terminal64 " + (Split-Path -Leaf (Split-Path -Parent $cim.ExecutablePath))
    }
    if ($n -match '^pythonw?$' -and -not $cl) { return "$n (no command line: run elevated)" }
    return $n
}

function Write-Sample([string]$Path) {
    $ts = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    $cims = @{}
    foreach ($c in Get-CimInstance Win32_Process) { $cims[[int]$c.ProcessId] = $c }
    $procs = Get-Process
    $want = @($procs | Where-Object { $names -contains $_.ProcessName })
    $big = @($procs | Sort-Object PrivateMemorySize64 -Descending | Select-Object -First $Top)
    $sel = @($want + $big | Sort-Object Id -Unique)
    $rows = foreach ($p in $sel) {
        $cim = $cims[[int]$p.Id]
        $ppid = $null
        if ($cim) { $ppid = $cim.ParentProcessId }
        [pscustomobject]@{
            ts = $ts; kind = "proc"; pid = $p.Id; ppid = $ppid; name = $p.ProcessName; label = (Get-Label $p $cim)
            ws_mb = [math]::Round($p.WorkingSet64 / 1MB, 1); private_mb = [math]::Round($p.PrivateMemorySize64 / 1MB, 1)
            peak_ws_mb = [math]::Round($p.PeakWorkingSet64 / 1MB, 1)
            commit_mb = $null; commit_limit_mb = $null; commit_peak_mb = $null; avail_mb = $null
        }
    }
    $m = [BtPerfInfo]::Get()
    if (-not $m) { throw "GetPerformanceInfo failed" }
    $sys = [pscustomobject]@{
        ts = $ts; kind = "system"; pid = $null; ppid = $null; name = "system"; label = "system"
        ws_mb = $null; private_mb = $null; peak_ws_mb = $null
        commit_mb = [math]::Round($m[0] / 1MB, 0); commit_limit_mb = [math]::Round($m[1] / 1MB, 0)
        commit_peak_mb = [math]::Round($m[2] / 1MB, 0); avail_mb = [math]::Round($m[3] / 1MB, 0)
    }
    @($rows) + $sys | Export-Csv -Path $Path -Append -NoTypeInformation -Encoding UTF8
    $mine = ($rows | Where-Object { $_.label -like "botterter *" } | Measure-Object private_mb -Sum).Sum
    Write-Host ("{0}  commit {1:N1} / {2:N1} GB (peak since boot {3:N1}), free {4:N1} GB, botterter private {5:N1} GB" -f `
        (Get-Date).ToString("HH:mm"), ($sys.commit_mb / 1024), ($sys.commit_limit_mb / 1024), `
        ($sys.commit_peak_mb / 1024), ($sys.avail_mb / 1024), ($mine / 1024))
}

if ($Summarize) {
    $all = Import-Csv $Summarize
    $sysRows = @($all | Where-Object { $_.kind -eq "system" })
    if ($sysRows.Count -eq 0) { throw "no system rows in $Summarize" }
    $first = $sysRows[0].ts
    $last = $sysRows[-1].ts
    Write-Host "$Summarize : $($sysRows.Count) samples, $first .. $last (UTC)"
    Write-Host "per label (processes with the same label summed per sample; MB):"
    $per = $all | Where-Object { $_.kind -eq "proc" } | Group-Object label | ForEach-Object {
        $samples = @($_.Group | Group-Object ts | ForEach-Object {
            [pscustomobject]@{
                priv = ($_.Group | ForEach-Object { [double]$_.private_mb } | Measure-Object -Sum).Sum
                ws = ($_.Group | ForEach-Object { [double]$_.ws_mb } | Measure-Object -Sum).Sum
                n = $_.Count
            }
        })
        [pscustomobject]@{
            label = $_.Name
            samples = $samples.Count
            procs = ($samples | Measure-Object n -Maximum).Maximum
            private_med = [math]::Round((Get-Median ($samples | ForEach-Object { $_.priv })), 0)
            private_max = [math]::Round(($samples | Measure-Object priv -Maximum).Maximum, 0)
            ws_med = [math]::Round((Get-Median ($samples | ForEach-Object { $_.ws })), 0)
            ws_max = [math]::Round(($samples | Measure-Object ws -Maximum).Maximum, 0)
        }
    }
    $per | Sort-Object private_max -Descending | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
    $commit = @($sysRows | ForEach-Object { [double]$_.commit_mb })
    $limit = @($sysRows | ForEach-Object { [double]$_.commit_limit_mb })
    $avail = @($sysRows | ForEach-Object { [double]$_.avail_mb })
    $peak = @($sysRows | ForEach-Object { [double]$_.commit_peak_mb })
    $fmt = "system: commit median {0:N0} / max {1:N0} MB of limit {2:N0} MB (peak since boot {3:N0}); " + `
        "free memory median {4:N0} / min {5:N0} MB"
    Write-Host ($fmt -f (Get-Median $commit), ($commit | Measure-Object -Maximum).Maximum, `
        ($limit | Measure-Object -Maximum).Maximum, ($peak | Measure-Object -Maximum).Maximum, (Get-Median $avail), `
        ($avail | Measure-Object -Minimum).Minimum)
    return
}

$admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
    [Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $admin) {
    Write-Warning "not elevated: the services' processes cannot be labelled (their command lines are hidden). Run from an elevated PowerShell."
}
if (-not $OutDir) { $OutDir = Join-Path $root "logs" }
New-Item -ItemType Directory -Force $OutDir | Out-Null
$out = Join-Path $OutDir ("mem_watch_{0}.csv" -f (Get-Date).ToString("yyyyMMdd_HHmm"))
$end = [datetime]::MaxValue
if ($Hours -gt 0) { $end = (Get-Date).AddHours($Hours) }
Write-Host "mem_watch: every $IntervalSec s -> $out (Ctrl+C to stop)"
while ((Get-Date) -lt $end) {
    try { Write-Sample $out } catch { Write-Warning "sample failed: $_" }
    Start-Sleep -Seconds $IntervalSec
}
Write-Host "done: $out  (summary: powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Summarize $out)"
