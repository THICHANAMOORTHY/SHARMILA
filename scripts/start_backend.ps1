# Start BatteryChain AI Backend (FastAPI + Uvicorn)
Push-Location "$PSScriptRoot\..\backend"
& "$PSScriptRoot\..\.venv\Scripts\uvicorn.exe" app.main:app --reload --host 0.0.0.0 --port 8000
Pop-Location
