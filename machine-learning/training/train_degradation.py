from __future__ import annotations

from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import PolynomialFeatures, StandardScaler

from preprocessing.pipeline import split_by_battery

DEG_FEATURES = ["equivalent_full_cycles", "energy_throughput_wh", "avg_temperature_c"]


def train_degradation_model(df: pd.DataFrame, models_dir, seed: int = 42) -> Dict[str, Any]:
    """
    Trains Linear Regression baseline and Polynomial degree-2 comparison
    forecasting SOH against equivalent full cycles & energy throughput.
    """
    train_df, test_df = split_by_battery(df, test_fraction=0.25, seed=seed)
    X_train = train_df[DEG_FEATURES].to_numpy(dtype=float)
    y_train = train_df["soh_percent"].to_numpy(dtype=float)
    X_test = test_df[DEG_FEATURES].to_numpy(dtype=float)
    y_test = test_df["soh_percent"].to_numpy(dtype=float)

    lin = Pipeline([("scaler", StandardScaler()), ("model", LinearRegression())])
    poly = Pipeline(
        [("poly", PolynomialFeatures(degree=2, include_bias=False)), ("scaler", StandardScaler()), ("model", LinearRegression())]
    )

    lin.fit(X_train, y_train)
    poly.fit(X_train, y_train)

    p_lin = lin.predict(X_test)
    p_poly = poly.predict(X_test)

    res = {
        "LinearRegression": {
            "mae": round(float(mean_absolute_error(y_test, p_lin)), 4),
            "rmse": round(float(np.sqrt(mean_squared_error(y_test, p_lin))), 4),
            "r2": round(float(r2_score(y_test, p_lin)), 4),
        },
        "PolynomialDeg2": {
            "mae": round(float(mean_absolute_error(y_test, p_poly)), 4),
            "rmse": round(float(np.sqrt(mean_squared_error(y_test, p_poly))), 4),
            "r2": round(float(r2_score(y_test, p_poly)), 4),
        },
    }

    best_name = min(res.keys(), key=lambda k: res[k]["rmse"])
    best_pipe = lin if best_name == "LinearRegression" else poly
    joblib.dump(best_pipe, models_dir / "degradation_model.joblib")

    return {
        "selected_model": best_name,
        "artifact_file": "degradation_model.joblib",
        "feature_names": DEG_FEATURES,
        "metrics": res[best_name],
        "comparison": res,
    }
