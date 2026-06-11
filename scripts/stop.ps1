param(
  [switch]$Quiet
)

$ErrorActionPreference = 'SilentlyContinue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RuntimeDir = Join-Path $Root 'data\runtime'

function Stop-ProcessTree($Name, $PidFile) {
  if (-not (Test-Path $PidFile)) {
    if (-not $Quiet) { Write-Host "$Name pid file not found." }
    return
  }

  $pidText = (Get-Content $PidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
  $targetPid = 0
  if (-not [int]::TryParse($pidText, [ref]$targetPid)) {
    if (-not $Quiet) { Write-Host "$Name pid is invalid." }
    return
  }

  $process = Get-Process -Id $targetPid -ErrorAction SilentlyContinue
  if (-not $process) {
    if (-not $Quiet) { Write-Host "$Name is not running." }
    return
  }

  & taskkill.exe /PID $targetPid /T /F | Out-Null
  if (-not $Quiet) { Write-Host "Stopped $Name, PID $targetPid." }
}

Stop-ProcessTree 'frontend' (Join-Path $RuntimeDir 'frontend.pid')
Stop-ProcessTree 'backend' (Join-Path $RuntimeDir 'backend.pid')

Remove-Item -LiteralPath (Join-Path $RuntimeDir 'frontend.pid'), (Join-Path $RuntimeDir 'backend.pid'), (Join-Path $RuntimeDir 'ports.txt') -Force -ErrorAction SilentlyContinue

if (-not $Quiet) {
  Write-Host 'Stopped services.'
}
