$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

$LocalVenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"
$ParentVenvPython = Join-Path (Split-Path -Parent $Root) "backend\.venv\Scripts\python.exe"

if (Test-Path $LocalVenvPython) {
  $PythonExe = $LocalVenvPython
} elseif (Test-Path $ParentVenvPython) {
  $PythonExe = $ParentVenvPython
} else {
  $PythonExe = "python"
}

Write-Host "Starting Offscript backend on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
$backendProc = Start-Process -FilePath $PythonExe `
  -ArgumentList "-m", "uvicorn", "app.main:app", "--reload", "--port", "8000" `
  -WorkingDirectory $BackendDir `
  -PassThru

Write-Host "Starting Offscript frontend on http://localhost:5173 ..." -ForegroundColor Cyan
try {
  Push-Location $FrontendDir
  npm run dev
} finally {
  Pop-Location
  if ($backendProc -and -not $backendProc.HasExited) {
    Write-Host "Stopping backend (PID $($backendProc.Id))..." -ForegroundColor Yellow
    Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
  }
}
