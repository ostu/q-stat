<#
.SYNOPSIS
  Q-Stat: publish the verified production build to q-stat.ru over SSH (WebHost1), check it, roll back.

.DESCRIPTION
  One command for the whole publication: the commit GitHub has as main (exported with git archive, never the
  working tree), tool tests, production build and release check (browser) of that export,
  deterministic package, SSH preflight (pinned host key, paths, disk, lock), upload to a staging folder outside
  www/, SHA-256 verification, atomic switch of the document root, server-side and HTTP checks of the new
  version, automatic rollback on failure. Details: _docs/DEPLOYMENT.md.

.EXAMPLE
  .\deploy-production.ps1 -DryRun      # everything except upload and switch; changes nothing on the server
.EXAMPLE
  .\deploy-production.ps1              # publish (asks for confirmation; -Yes to skip the question)
.EXAMPLE
  .\deploy-production.ps1 -Status      # what is live, deploy record, backups, lock, disk
.EXAMPLE
  .\deploy-production.ps1 -Rollback    # changes nothing: lists backups and names the suggested one
  .\deploy-production.ps1 -Rollback -To <backup id>   # replace the live site with that backup (id required)
.EXAMPLE
  .\deploy-production.ps1 -Unlock      # release the lock of a run stopped before its switch (removes no folder)
#>
[CmdletBinding()]
param(
    [switch]$DryRun,
    [switch]$Status,
    [switch]$Rollback,
    [string]$To,
    [string]$Commit,
    [switch]$Unlock,
    [switch]$Yes,
    [switch]$VerifyAll,
    [ValidateSet('production', 'sandbox')]
    [string]$Target = 'production',
    # sandbox tests only (see tools/deploy/sandbox_tests.py)
    [switch]$SkipChecks,
    [string]$Fault,
    [int]$BudgetMb = -1
)

$ErrorActionPreference = 'Stop'
$modes = @($DryRun, $Status, $Rollback, $Unlock) | Where-Object { $_ }
if ($modes.Count -gt 1) {
    Write-Host 'Use only one of -DryRun, -Status, -Rollback, -Unlock.'
    exit 1
}

$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $repo
$python = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host 'The project .venv is required (tests and the browser release check use it). See _docs/DEPLOYMENT.md.'
    exit 1
}

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONUTF8 = '1'

$command = 'deploy'
if ($Status) { $command = 'status' }
if ($Rollback) { $command = 'rollback' }
if ($Unlock) { $command = 'unlock' }

$argList = @('-m', 'tools.deploy.local', $command, '--target', $Target)
if ($DryRun) { $argList += '--dry-run' }
if ($Yes) { $argList += '--yes' }
if ($VerifyAll) { $argList += '--verify-all' }
if ($To) { $argList += @('--to', $To) }
if ($Commit) { $argList += @('--commit', $Commit) }
if ($SkipChecks) { $argList += '--skip-checks' }
if ($Fault) { $argList += @('--fault', $Fault) }
if ($BudgetMb -ge 0) { $argList += @('--budget-mb', "$BudgetMb") }

& $python @argList
exit $LASTEXITCODE
