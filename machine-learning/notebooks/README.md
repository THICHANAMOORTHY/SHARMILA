# Reference Kaggle Notebooks

Three external reference notebooks are specified in the project requirements:

1. **Anomaly Detection:** `sameerudgirkar/anomaly-detection-on-battery-health-nasa-dataset`  
   https://www.kaggle.com/code/sameerudgirkar/anomaly-detection-on-battery-health-nasa-dataset
2. **Remaining Useful Lifetime Prediction:** `sasakitetsuya/remaining-useful-lifetime-prediction`  
   https://www.kaggle.com/code/sasakitetsuya/remaining-useful-lifetime-prediction
3. **Predictive Maintenance Batteries RUL:** `vasanthkumarch/predictive-maintenance-batteries-rul`  
   https://www.kaggle.com/code/vasanthkumarch/predictive-maintenance-batteries-rul

## Authentication Requirement

When running `kaggle kernels pull ...` in this environment without Kaggle credentials, the Kaggle CLI returned:
`Authentication required to call the Kaggle API.`

To download and inspect these reference notebooks locally:
1. Run `.\.venv\Scripts\kaggle.exe auth login` (OAuth) **or** generate an API token at https://www.kaggle.com/settings/api and save it to `%USERPROFILE%\.kaggle\access_token` (or `$env:KAGGLE_API_TOKEN`).
2. Run `.\machine-learning\notebooks\pull_notebooks.ps1`.
3. Review downloaded `.ipynb` code before executing, and verify dataset compatibility (note that `sasakitetsuya/remaining-useful-lifetime-prediction` and `vasanthkumarch/predictive-maintenance-batteries-rul` may reference different RUL datasets rather than `patrickfleith/nasa-battery-dataset`).
