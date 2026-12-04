# BatteryChain AI - Windows PowerShell Setup Script
$ErrorActionPreference = "Stop"

Write-Host "1. Creating Python virtual environment..."
if (-not (Test-Path ".venv")) {
    python -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt -r machine-learning/requirements.txt

Write-Host "2. Installing Frontend npm dependencies..."
Push-Location frontend
npm install
Pop-Location

Write-Host "3. Copying .env templates if not present..."
if (-not (Test-Path "backend\.env")) { Copy-Item "backend\.env.example" "backend\.env" }
if (-not (Test-Path "frontend\.env")) { Copy-Item "frontend\.env.example" "frontend\.env" }

Write-Host "Setup complete!"
