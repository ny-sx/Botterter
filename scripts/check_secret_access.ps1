# Lists who besides SYSTEM and Administrators can get at secrets\ or change the GOLD approvals journal, one line each:
#   <path>|<who>|<rights>
# No line = closed as intended. Changes nothing and prints no file contents. Used by scripts\setup_secrets.ps1 after it
# locked the folders, and once a day by the ops service (ops/secret_access.py), which tells the human on Discord.
#
# Why (2026-12-25): the interactive user had Full Control on secrets\ and nobody noticed. The research agent runs as
# that user, so it could read the Discord token and change the records it must not see. Opening the folder in Explorer
# and pressing "Continue" adds exactly such an entry: edit the files from an elevated editor instead.
param(
    [Parameter(Mandatory = $true)][string]$Secrets,
    [Parameter(Mandatory = $true)][string]$Journal       # a folder: others may read it, nobody else may write
)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$trusted = @("S-1-5-18", "S-1-5-32-544")                 # SYSTEM, Administrators
$readOnly = 0x1200A9                                     # ReadAndExecute + Synchronize
$sidType = [Security.Principal.SecurityIdentifier]

function Get-Name($sid) {
    try { $sid.Translate([Security.Principal.NTAccount]).Value } catch { $sid.Value }
}

function Show-Others([string]$path, [bool]$mayRead) {
    $acl = Get-Acl -LiteralPath $path
    $owner = $acl.GetOwner($sidType)
    if ($trusted -notcontains $owner.Value) { "$path|$(Get-Name $owner)|owner" }      # an owner can rewrite the list
    foreach ($r in $acl.GetAccessRules($true, $true, $sidType)) {
        if ($r.AccessControlType -ne "Allow" -or $trusted -contains $r.IdentityReference.Value) { continue }
        if ($mayRead -and (([int]$r.FileSystemRights -band (-bnot $readOnly)) -eq 0)) { continue }
        "$path|$(Get-Name $r.IdentityReference)|$($r.FileSystemRights)"
    }
}

foreach ($d in @(@($Secrets, $false), @($Journal, $true))) {
    if (-not (Test-Path -LiteralPath $d[0])) { "$($d[0])||missing"; continue }
    Show-Others $d[0] $d[1]
    Get-ChildItem -LiteralPath $d[0] -Recurse -Force | ForEach-Object {
        # a file that ops replaced or removed meanwhile (*.tmp, SQLite's -journal) is not a finding
        try { Show-Others $_.FullName $d[1] } catch { if (Test-Path -LiteralPath $_.FullName) { throw } }
    }
}
