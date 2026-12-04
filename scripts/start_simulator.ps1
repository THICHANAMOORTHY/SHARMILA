# Start BatteryChain AI Standalone Simulator
param(
    [string]$Scenario = "normal_operation",
    [int]$Steps = 60
)
& "$PSScriptRoot\..\.venv\Scripts\python.exe" "$PSScriptRoot\..\simulator\battery_simulator.py" --scenario $Scenario --steps $Steps
