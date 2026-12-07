# One-time: create the git repository for botterter and make the first commit.
# Run AFTER installing git (winget install --id Git.Git -e). Normal (non-admin) PowerShell is fine.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$git = (Get-Command git -ErrorAction SilentlyContinue).Source
if (-not $git) { $git = "C:\Program Files\Git\cmd\git.exe" }
if (-not (Test-Path $git)) { throw "git not found. Install it first: winget install --id Git.Git -e" }
Set-Location $root
if (-not (Test-Path (Join-Path $root ".git"))) {
    & $git init -q -b main
}
# repository-local identity (not your personal account): commits are made by the automation
& $git config user.name "botterter"
& $git config user.email "botterter@localhost"
& $git config core.autocrlf false
& $git add -A
& $git commit -q -m "initial commit: botterter framework, strategies, wiki, reports"
& $git log --oneline -1
Write-Host "Tracked files:" (& $git ls-files | Measure-Object).Count
Write-Host "Check that secrets are NOT tracked (should print nothing):"
& $git ls-files secrets data .venv
