from __future__ import annotations

from typing import Any, Dict, List

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

from preprocessing.pipeline import FEATURE_NAMES, NASA_EOL_CAPACITY_AH, split_by_battery


def _prepare_rul_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, List[str]]:
    """
    Calculates remaining cycles until explicit EOL threshold (80% capacity = 1.60 Ah).
    Censored battery histories that never reach EOL or start below EOL are excluded rather than fabricated.
    """
    valid_rows = []
    excluded_batteries: List[str] = []

    for bat_id, grp in df.groupby("battery_id"):
        grp = grp.sort_values("cycle_number").reset_index(drop=True)
        # Must start healthy (>= 1.65 Ah) and reach EOL (<= 1.60 Ah)
        if grp["capacity_ah"].iloc[0] < 1.65:
            excluded_batteries.append(f"{bat_id}(started_below_threshold)")
            continue
        eol_hits = grp[grp["capacity_ah"] <= NASA_EOL_CAPACITY_AH]
        if eol_hits.empty:
            excluded_batteries.append(f"{bat_id}(censored_no_eol)")
            continue
        eol_cycle = int(eol_hits["cycle_number"].iloc[0])
        sub = grp[grp["cycle_number"] <= eol_cycle].copy()
        sub["rul_cycles"] = eol_cycle - sub["cycle_number"]
        valid_rows.append(sub)

    if not valid_rows:
        raise RuntimeError("No uncensored battery histories reached the EOL threshold.")
    return pd.concat(valid_rows, ignore_index=True), excluded_batteries


def train_rul_model(df: pd.DataFrame, models_dir, seed: int = 42) -> Dict[str, Any]:
    rul_df, excluded = _prepare_rul_dataframe(df)
    train_df, test_df = split_by_battery(rul_df, test_fraction=0.3, seed=seed)

    X_train = train_df[FEATURE_NAMES].to_numpy(dtype=float)
    y_train = train_df["rul_cycles"].to_numpy(dtype=float)
    X_test = test_df[FEATURE_NAMES].to_numpy(dtype=float)
    y_test = test_df["rul_cycles"].to_numpy(dtype=float)

    candidates = {
        "RandomForestRegressor": Pipeline(
            [("scaler", StandardScaler()), ("model", RandomForestRegressor(n_estimators=200, max_depth=10, random_state=seed, n_jobs=-1))]
        ),
        "XGBRegressor": Pipeline(
            [("scaler", StandardScaler()), ("model", XGBRegressor(n_estimators=200, max_depth=4, learning_rate=0.05, random_state=seed, n_jobs=2))]
        ),
        "LinearDegradationBaseline": Pipeline(
            [("scaler", StandardScaler()), ("model", LinearRegression())]
        ),
    }

    results: Dict[str, Dict[str, float]] = {}
    fitted: Dict[str, Pipeline] = {}
    preds: Dict[str, np.ndarray] = {}

    for name, pipe in candidates.items():
        pipe.fit(X_train, y_train)
        p = np.clip(pipe.predict(X_test), 0.0, None)
        results[name] = {
            "mae_cycles": round(float(mean_absolute_error(y_test, p)), 3),
            "rmse_cycles": round(float(np.sqrt(mean_squared_error(y_test, p))), 3),
            "r2": round(float(r2_score(y_test, p)), 4),
        }
        fitted[name] = pipe
        preds[name] = p

    best_name = min(results.keys(), key=lambda k: results[k]["rmse_cycles"])
    best_pipe = fitted[best_name]
    best_pred = preds[best_name]

    fig, ax = plt.subplots(figsize=(5.5, 4), dpi=130)
    ax.scatter(y_test, best_pred, alpha=0.6, s=16, color="#38BDF8")
    ax.plot([0, max(y_test.max(), best_pred.max())], [0, max(y_test.max(), best_pred.max())], "r--", linewidth=1.2)
    ax.set_xlabel("Actual RUL (cycles)")
    ax.set_ylabel("Predicted RUL (cycles)")
    ax.set_title(f"RUL Actual vs Predicted ({best_name})")
    plt.tight_layout()
    fig.savefig(models_dir / "rul_evaluation.png")
    plt.close(fig)

    joblib.dump(best_pipe, models_dir / "rul_model.joblib")

    return {
        "selected_model": best_name,
        "artifact_file": "rul_model.joblib",
        "feature_names": FEATURE_NAMES,
        "eol_definition": "80% rated 2.0Ah capacity (1.60Ah); academic reference only, not universal retirement rule",
        "excluded_censored_histories": excluded,
        "train_batteries": sorted(train_df["battery_id"].unique().tolist()),
        "test_batteries": sorted(test_df["battery_id"].unique().tolist()),
        "metrics": results[best_name],
        "comparison": results,
    }
