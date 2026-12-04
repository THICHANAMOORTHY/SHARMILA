from __future__ import annotations

from typing import Any, Dict

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from preprocessing.pipeline import FEATURE_NAMES, split_by_battery


def _eval_reg(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    return {
        "mae": round(float(mean_absolute_error(y_true, y_pred)), 4),
        "rmse": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 4),
        "r2": round(float(r2_score(y_true, y_pred)), 4),
    }


def train_soh_model(df: pd.DataFrame, models_dir, seed: int = 42) -> Dict[str, Any]:
    """
    Trains Random Forest Regressor baseline and compares with GradientBoosting and Ridge
    on battery-grouped splits (zero leakage across batteries; Capacity excluded from inputs).
    """
    train_df, test_df = split_by_battery(df, test_fraction=0.25, seed=seed)
    X_train = train_df[FEATURE_NAMES].to_numpy(dtype=float)
    y_train = train_df["soh_percent"].to_numpy(dtype=float)
    X_test = test_df[FEATURE_NAMES].to_numpy(dtype=float)
    y_test = test_df["soh_percent"].to_numpy(dtype=float)

    candidates = {
        "RandomForestRegressor": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("model", RandomForestRegressor(n_estimators=200, max_depth=12, random_state=seed, n_jobs=-1)),
            ]
        ),
        "GradientBoostingRegressor": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("model", GradientBoostingRegressor(n_estimators=200, max_depth=4, random_state=seed)),
            ]
        ),
        "Ridge": Pipeline(
            [
                ("scaler", StandardScaler()),
                ("model", Ridge(alpha=1.0)),
            ]
        ),
    }

    results: Dict[str, Dict[str, float]] = {}
    fitted: Dict[str, Pipeline] = {}
    preds: Dict[str, np.ndarray] = {}

    for name, pipe in candidates.items():
        pipe.fit(X_train, y_train)
        p = pipe.predict(X_test)
        results[name] = _eval_reg(y_test, p)
        fitted[name] = pipe
        preds[name] = p

    best_name = min(results.keys(), key=lambda k: results[k]["rmse"])
    best_pipe = fitted[best_name]
    best_pred = preds[best_name]

    # Save Actual vs Predicted and Residual plot
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), dpi=130)
    axes[0].scatter(y_test, best_pred, alpha=0.5, s=14, color="#22C55E")
    axes[0].plot([y_test.min(), y_test.max()], [y_test.min(), y_test.max()], "r--", linewidth=1.2)
    axes[0].set_xlabel("Actual SOH (%)")
    axes[0].set_ylabel("Predicted SOH (%)")
    axes[0].set_title(f"SOH Actual vs Predicted ({best_name})")

    residuals = y_test - best_pred
    axes[1].hist(residuals, bins=25, color="#38BDF8", edgecolor="#0F172A")
    axes[1].set_xlabel("Residual (Actual - Predicted SOH %)")
    axes[1].set_title("SOH Residual Distribution")
    plt.tight_layout()
    fig.savefig(models_dir / "soh_evaluation.png")
    plt.close(fig)

    joblib.dump(best_pipe, models_dir / "soh_model.joblib")

    return {
        "selected_model": best_name,
        "artifact_file": "soh_model.joblib",
        "feature_names": FEATURE_NAMES,
        "train_batteries": sorted(train_df["battery_id"].unique().tolist()),
        "test_batteries": sorted(test_df["battery_id"].unique().tolist()),
        "metrics": results[best_name],
        "comparison": results,
    }
