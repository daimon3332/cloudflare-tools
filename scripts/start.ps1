param(
  [switch]$NoBrowser,
  [switch]$NoInstall
)

$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RuntimeDir = Join-Path $Root 'data\runtime'
$FrontendDir = Join-Path $Root 'frontend'
$StopScript = Join-Path $PSScriptRoot 'stop.ps1'

function Assert-Command($Name) {
  if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
    throw "Command not found: $Name"
  }
}

function Test-FreePort($Port) {
  $listener = $null
  try {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Parse('127.0.0.1'), $Port)
    $listener.Start()
    return $true
  } catch {
    return $false
  } finally {
    if ($listener) { $listener.Stop() }
  }
}

function Get-FreePort($StartPort) {
  for ($port = $StartPort; $port -lt ($StartPort + 2000); $port++) {
    if (Test-FreePort $port) { return $port }
  }
  throw "No available port found from $StartPort"
}

function Wait-Http($Url, $Name) {
  for ($i = 0; $i -lt 60; $i++) {
    try {
      Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2 | Out-Null
      Write-Host "$Name ready: $Url"
      return
    } catch {
      Start-Sleep -Seconds 1
    }
  }
  Write-Warning "$Name did not respond in time: $Url"
}

function Ensure-Dependencies {
  Assert-Command python
  Assert-Command npm

  if (-not $NoInstall) {
    python -c "import fastapi, uvicorn, aiohttp, pydantic" 2>$null
    if ($LASTEXITCODE -ne 0) {
      Write-Host 'Installing Python dependencies...'
      python -m pip install -r (Join-Path $Root 'backend\requirements.txt')
      if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
    }

    if (-not (Test-Path (Join-Path $FrontendDir 'node_modules'))) {
      Write-Host 'Installing frontend dependencies...'
      Push-Location $FrontendDir
      try {
        npm install
        if ($LASTEXITCODE -ne 0) { throw 'npm install failed.' }
      } finally {
        Pop-Location
      }
    }
  }
}

if (Test-Path $StopScript) {
  & $StopScript -Quiet
}

Ensure-Dependencies
New-Item -ItemType Directory -Path $RuntimeDir -Force | Out-Null

$backendPort = Get-FreePort 18000
$frontendPort = Get-FreePort 19000
$backendUrl = "http://127.0.0.1:$backendPort"
$frontendUrl = "http://127.0.0.1:$frontendPort"

$backendOut = Join-Path $RuntimeDir 'backend.out.log'
$backendErr = Join-Path $RuntimeDir 'backend.err.log'
$frontendOut = Join-Path $RuntimeDir 'frontend.out.log'
$frontendErr = Join-Path $RuntimeDir 'frontend.err.log'
Remove-Item -LiteralPath $backendOut, $backendErr, $frontendOut, $frontendErr -Force -ErrorAction SilentlyContinue

$backendArgs = @('-m', 'uvicorn', 'backend.app.main:app', '--host', '127.0.0.1', '--port', "$backendPort")
$backend = Start-Process -FilePath 'python' -ArgumentList $backendArgs -WorkingDirectory $Root -WindowStyle Hidden -RedirectStandardOutput $backendOut -RedirectStandardError $backendErr -PassThru

$frontendCommand = "set VITE_BACKEND_URL=$backendUrl&& npm run dev -- --host 127.0.0.1 --port $frontendPort --strictPort"
$frontend = Start-Process -FilePath 'cmd.exe' -ArgumentList @('/d', '/s', '/c', $frontendCommand) -WorkingDirectory $FrontendDir -WindowStyle Hidden -RedirectStandardOutput $frontendOut -RedirectStandardError $frontendErr -PassThru

Set-Content -Path (Join-Path $RuntimeDir 'backend.pid') -Value $backend.Id -Encoding ASCII
Set-Content -Path (Join-Path $RuntimeDir 'frontend.pid') -Value $frontend.Id -Encoding ASCII
@(
  "backend_port=$backendPort"
  "frontend_port=$frontendPort"
  "backend_url=$backendUrl"
  "frontend_url=$frontendUrl"
) | Set-Content -Path (Join-Path $RuntimeDir 'ports.txt') -Encoding UTF8

Write-Host "Backend PID: $($backend.Id), URL: $backendUrl"
Write-Host "Frontend PID: $($frontend.Id), URL: $frontendUrl"
Write-Host "Runtime files: $RuntimeDir"

Wait-Http "$backendUrl/api/rules" 'Backend'
Wait-Http $frontendUrl 'Frontend'

if (-not $NoBrowser) {
  Start-Process $frontendUrl | Out-Null
}

Write-Host ''
Write-Host 'Started successfully.'
Write-Host "Open: $frontendUrl"
Write-Host 'Use stop.bat to stop both services.'
