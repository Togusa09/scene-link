param(
    [string]$VenvPath = ".venv",
    [string]$Python = "python"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvFull = Join-Path $scriptDir $VenvPath

Write-Host "Creating virtual environment at: $venvFull" -ForegroundColor Cyan
if (-not (Test-Path $venvFull)) {
    & $Python -m venv $venvFull
} else {
    Write-Host "Virtual environment already exists: $venvFull" -ForegroundColor DarkYellow
}

$pythonExe = Join-Path $venvFull "Scripts\python.exe"
if (-not (Test-Path $pythonExe)) { throw "Could not find python in created venv: $pythonExe" }

$req = Join-Path $scriptDir "dev-requirements.txt"
if (-not (Test-Path $req)) {
    Write-Host "dev-requirements.txt not found in plugin folder; creating with 'pytest'" -ForegroundColor Yellow
    "pytest" | Out-File -FilePath $req -Encoding utf8
}

Write-Host "Installing dev requirements from: $req" -ForegroundColor Cyan
& $pythonExe -m pip install -r $req

Write-Host "Dev setup complete. Activate the venv with:`n. $VenvPath\Scripts\Activate.ps1`" -ForegroundColor Green
