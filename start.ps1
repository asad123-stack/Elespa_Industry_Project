[CmdletBinding()]
param(
    [switch]$WithTelemetry
)

$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Set-Location -LiteralPath $root

foreach ($configFile in @(".env", "frontend\.env")) {
    if (-not (Test-Path -LiteralPath (Join-Path $root $configFile))) {
        throw "Missing $configFile. Copy its .env.example file and configure it before starting."
    }
}

$pythonLauncher = Get-Command py -ErrorAction SilentlyContinue
if ($null -eq $pythonLauncher) {
    $pythonLauncher = Get-Command python -ErrorAction SilentlyContinue
}
if ($null -eq $pythonLauncher) {
    throw "Python 3 is required. Install Python and ensure 'py' or 'python' is on PATH."
}

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$createdVenv = -not (Test-Path -LiteralPath $venvPython)
if ($createdVenv) {
    if ($pythonLauncher.Name -eq "py.exe") {
        & $pythonLauncher.Source -3 -m venv (Join-Path $root ".venv")
    } else {
        & $pythonLauncher.Source -m venv (Join-Path $root ".venv")
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create the Python virtual environment."
    }
}

$checkPython = "import fastapi, uvicorn, sqlalchemy, alembic"
& $venvPython -c $checkPython 2>$null
$installPythonDependencies = $createdVenv -or ($LASTEXITCODE -ne 0)
if ($installPythonDependencies) {
    & $venvPython -m pip install -r (Join-Path $root "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "Installing Python dependencies failed."
    }
}

$npmCommand = Get-Command npm.cmd -ErrorAction SilentlyContinue
if ($null -eq $npmCommand) {
    throw "Node.js and npm are required. Install them and ensure npm is on PATH."
}
$vitePackage = Join-Path $root "frontend\node_modules\vite\package.json"
if (-not (Test-Path -LiteralPath $vitePackage)) {
    & $npmCommand.Source --prefix (Join-Path $root "frontend") install
    if ($LASTEXITCODE -ne 0) {
        throw "Installing frontend dependencies failed."
    }
}

& $venvPython -m alembic upgrade head
if ($LASTEXITCODE -ne 0) {
    throw "Database migrations failed. Check DATABASE_URL in .env and confirm the database is reachable."
}

function Start-ProjectWindow([string]$Command) {
    $encodedCommand = [Convert]::ToBase64String(
        [Text.Encoding]::Unicode.GetBytes($Command)
    )
    Start-Process -FilePath "powershell.exe" -ArgumentList @(
        "-NoExit",
        "-EncodedCommand",
        $encodedCommand
    ) | Out-Null
}

$quotedRoot = "'" + $root.Replace("'", "''") + "'"
$quotedPython = "'" + $venvPython.Replace("'", "''") + "'"
$quotedNpm = "'" + $npmCommand.Source.Replace("'", "''") + "'"

Start-ProjectWindow "Set-Location -LiteralPath $quotedRoot; & $quotedPython -m uvicorn main:app --reload"
Start-ProjectWindow "Set-Location -LiteralPath (Join-Path $quotedRoot 'frontend'); & $quotedNpm run dev -- --host 127.0.0.1"

if ($WithTelemetry) {
    Start-ProjectWindow "Set-Location -LiteralPath $quotedRoot; & $quotedPython -m app.services.seed_telemetry"
}

Write-Host "API:      http://localhost:8000/docs"
Write-Host "Frontend: http://localhost:5173"
if ($WithTelemetry) {
    Write-Host "Synthetic telemetry simulator started."
} else {
    Write-Host "To also start the synthetic telemetry simulator, run: .\start.ps1 -WithTelemetry"
}
