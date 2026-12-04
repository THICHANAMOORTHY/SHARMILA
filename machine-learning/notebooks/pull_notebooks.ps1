# Pull Reference Kaggle Notebooks (requires Kaggle API authentication)
$ErrorActionPreference = "Stop"
$kaggle = "$PSScriptRoot\..\..\.venv\Scripts\kaggle.exe"

& $kaggle kernels pull sameerudgirkar/anomaly-detection-on-battery-health-nasa-dataset -p "$PSScriptRoot\anomaly" -m
& $kaggle kernels pull sasakitetsuya/remaining-useful-lifetime-prediction -p "$PSScriptRoot\rul" -m
& $kaggle kernels pull vasanthkumarch/predictive-maintenance-batteries-rul -p "$PSScriptRoot\maintenance" -m
