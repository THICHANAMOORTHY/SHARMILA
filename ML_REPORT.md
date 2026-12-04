# BatteryChain AI — Machine Learning Evaluation Report

---

## 1. Dataset & Attribution

- **Primary Dataset:** `patrickfleith/nasa-battery-dataset` (NASA Ames Prognostics Center of Excellence 18650 Li-ion Battery Dataset, v2)
- **URL:** https://www.kaggle.com/datasets/patrickfleith/nasa-battery-dataset
- **Inspected Local Cache:** 7,575 total files; `cleaned_dataset/metadata.csv` contains 7,565 entries (`2,815` charge, `2,794` discharge, `1,956` impedance) across 34 batteries (`B0005`–`B0056`).
- **Cleaning & Preprocessing (`machine-learning/preprocessing/pipeline.py`):**
  - Filtered to valid discharge cycles with numeric capacity in `[0.4, 2.4] Ah` (excluding aborted `0.0 Ah` cycles), yielding **2,553 clean discharge cycles across 34 batteries**.
  - Corrected current sign convention (`|Current_measured|`) because NASA records discharge current as negative while BatteryChain AI defines positive current as discharge.
  - Derived cumulative energy (`Wh`) and discharge throughput (`Ah` -> `equivalent_full_cycles` using 2.0 Ah nominal cell capacity).
  - Enforced **battery-grouped train/test splits** (`split_by_battery`) so cycles from the same cell never leak across train and test sets.
  - Excluded current-cycle `Capacity` from all input features.

---

## 2. Reference Kaggle Notebooks Status

| Reference Notebook | Target | Local Pull Status |
|---|---|---|
| `sameerudgirkar/anomaly-detection-on-battery-health-nasa-dataset` | Anomaly Detection | **Blocked by missing Kaggle CLI auth** (`Authentication required to call the Kaggle API.`). Documented algorithm families (Isolation Forest, LOF, DBSCAN, IQR, Elliptic Envelope). |
| `sasakitetsuya/remaining-useful-lifetime-prediction` | RUL Prediction | **Blocked by missing Kaggle CLI auth.** Uses sequential RUL methodology. |
| `vasanthkumarch/predictive-maintenance-batteries-rul` | Predictive Maintenance | **Blocked by missing Kaggle CLI auth.** |

Run `.\machine-learning\notebooks\pull_notebooks.ps1` after configuring `kaggle auth login` or `~/.kaggle/access_token` to download and inspect the `.ipynb` files locally.

---

## 3. Model Evaluation Results (Actual Run, Seed=42)

Training timestamp: `2026-12-04T15:10:33Z` (`scikit-learn 1.9.1`, `xgboost 3.4.1`, CPU execution).

### Model 1 — Anomaly Detection (`anomaly_model.joblib`)
- **Selected Algorithm:** `IsolationForest` (`n_estimators=200`, `contamination=0.05`) fitted on healthy normal-ambient cycles (`SOH >= 80%`, `15C <= ambient <= 35C`).
- **Observed Results:**
  - Normal held-out battery inlier rate: **0.479** (both `IsolationForest` and `LocalOutlierFactor`)
  - Controlled synthetic fault detection rate (voltage sag `-0.75V/cell`, `+22C` temp, `+1.5C` rate): **1.000**
- **Limitation:** The NASA discharge dataset contains no ground-truth fault labels, and held-out batteries operate at varying C-rates/ambient temperatures causing cross-battery distribution shift (`0.479` inlier rate). Synthetic fault detection is reported strictly as a sanity check, not real-world classification accuracy.

### Model 2 — State of Health Prediction (`soh_model.joblib`)
Target: `SOH = (Capacity_Ah / 2.0) * 100`.
| Model | MAE (%) | RMSE (%) | R² |
|---|---|---|---|
| **Ridge (Selected)** | **7.3828** | **10.2230** | **0.3153** |
| GradientBoostingRegressor | 7.8485 | 11.4778 | 0.1369 |
| RandomForestRegressor | 8.6743 | 15.8085 | -0.6373 |

- **Analysis:** Evaluating across all 34 NASA batteries mixes `4C` cold-chamber cells and high-load cells with `24C` standard cells on unseen battery IDs, which explains why linear `Ridge` generalized better than unregularized tree ensembles across heterogeneous operating regimes.
- Saved diagnostic plot: `machine-learning/models/soh_evaluation.png`.

### Model 3 — Remaining Useful Life Prediction (`rul_model.joblib`)
Explicit EOL Criterion: **80% capacity retention (`1.60 Ah` on 2.0 Ah NASA cells)** — academic reference only, not a universal retirement rule. Censored batteries that never reached `1.60 Ah` or started below `1.65 Ah` were excluded rather than fabricating labels.
| Model | MAE (cycles) | RMSE (cycles) | R² |
|---|---|---|---|
| **XGBRegressor (Selected)** | **9.246** | **10.878** | **0.7368** |
| RandomForestRegressor | 9.801 | 11.682 | 0.6964 |
| LinearDegradationBaseline | 22.664 | 24.402 | -0.3246 |

- Saved diagnostic plot: `machine-learning/models/rul_evaluation.png`.

### Model 4 — Degradation Forecasting (`degradation_model.joblib`)
Features: `equivalent_full_cycles`, `energy_throughput_wh`, `avg_temperature_c`.
| Model | MAE (%) | RMSE (%) | R² |
|---|---|---|---|
| **PolynomialDeg2 (Selected)** | **5.4018** | **6.8406** | **0.6934** |
| LinearRegression | 8.1965 | 9.8680 | 0.3620 |

---

## 4. Laboratory Dataset vs. 2S Physical Prototype Compatibility

- NASA data comes from single (`1S`) 2.0 Ah 18650 laboratory cells; the BatteryChain AI prototype uses a protected `2S` 7.4V 2.2 Ah pack.
- At inference time, `backend/app/ml/service.py` divides pack voltage by `series_cell_count` (`2`) to estimate average cell voltage (which cannot detect per-cell imbalance), normalizes current to `c_rate_mean = I / rated_capacity_ah`, and tags all 2S pack predictions with `applicability_status = "experimental_2s_pack"` (or `"out_of_distribution"` when outside `2.5V–4.35V/cell` or `0C–60C`).
- Real-world 2S ageing validation requires collecting field cycle history from the physical prototype or running dedicated calibration.
