# Run all BatteryChain AI automated tests
$ErrorActionPreference = "Stop"
Write-Host "Running Backend Pytest suite..."
& "$PSScriptRoot\..\.venv\Scripts\pytest.exe" "$PSScriptRoot\..\backend\tests" -v

if (Test-Path "$PSScriptRoot\..\machine-learning\tests") {
    Write-Host "Running ML Pytest suite..."
    & "$PSScriptRoot\..\.venv\Scripts\pytest.exe" "$PSScriptRoot\..\machine-learning\tests" -v
}

Write-Host "Running Frontend Vitest suite..."
Push-Location "$PSScriptRoot\..\frontend"
npm test
Pop-Location
