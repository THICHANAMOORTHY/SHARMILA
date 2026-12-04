from __future__ import annotations

import json
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import LocalOutlierFactor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from preprocessing.pipeline import FEATURE_NAMES, split_by_battery


def train_anomaly_model(df: pd.DataFrame, models_dir, seed: int = 42) -> Dict[str, Any]:
    """
    Reference: sameerudgirkar/anomaly-detection-on-battery-health-nasa-dataset
    Trains Isolation Forest on normal healthy cycles (SOH >= 80%, ambient ~24C)
    and compares with LocalOutlierFactor(novelty=True).
    """
    # Filter to normal operating regime (healthy cycles) for unsupervised fit
    normal_df = df[(df["soh_percent"] >= 80.0) & (df["ambient_temp_c"] >= 15.0) & (df["ambient_temp_c"] <= 35.0)]
    if len(normal_df) < 50:
        normal_df = df[df["soh_percent"] >= 75.0]

    train_df, test_df = split_by_battery(normal_df, test_fraction=0.25, seed=seed)
    X_train = train_df[FEATURE_NAMES].to_numpy(dtype=float)
    X_test_norm = test_df[FEATURE_NAMES].to_numpy(dtype=float)

    iso_pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("model", IsolationForest(n_estimators=200, contamination=0.05, random_state=seed)),
        ]
    )
    iso_pipe.fit(X_train)

    lof_pipe = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("model", LocalOutlierFactor(n_neighbors=20, contamination=0.05, novelty=True)),
        ]
    )
    lof_pipe.fit(X_train)

    # Controlled synthetic perturbation sanity check (strictly reported as synthetic, NOT real-world accuracy)
    rng = np.random.default_rng(seed)
    X_synth_anom = X_test_norm.copy()
    X_synth_anom[:, 0] -= 0.75  # severe voltage sag per cell
    X_synth_anom[:, 6] += 22.0  # elevated average temperature
    X_synth_anom[:, 7] += 25.0  # elevated max temperature
    X_synth_anom[:, 4] += 1.5   # high C-rate

    iso_norm_inlier_rate = float(np.mean(iso_pipe.predict(X_test_norm) == 1))
    iso_synth_detect_rate = float(np.mean(iso_pipe.predict(X_synth_anom) == -1))

    lof_norm_inlier_rate = float(np.mean(lof_pipe.predict(X_test_norm) == 1))
    lof_synth_detect_rate = float(np.mean(lof_pipe.predict(X_synth_anom) == -1))

    out_path = models_dir / "anomaly_model.joblib"
    joblib.dump(iso_pipe, out_path)

    return {
        "selected_model": "IsolationForest",
        "artifact_file": "anomaly_model.joblib",
        "feature_names": FEATURE_NAMES,
        "train_samples": int(len(X_train)),
        "test_normal_samples": int(len(X_test_norm)),
        "metrics": {
            "unsupervised_normal_inlier_rate": round(iso_norm_inlier_rate, 4),
            "controlled_synthetic_fault_detection_rate": round(iso_synth_detect_rate, 4),
            "evaluation_limitation": "NASA discharge dataset lacks ground-truth fault labels; synthetic fault detection rate is a sanity check only, not real-world accuracy.",
        },
        "comparison": {
            "IsolationForest": {
                "normal_inlier_rate": round(iso_norm_inlier_rate, 4),
                "synthetic_fault_detection_rate": round(iso_synth_detect_rate, 4),
            },
            "LocalOutlierFactor": {
                "normal_inlier_rate": round(lof_norm_inlier_rate, 4),
                "synthetic_fault_detection_rate": round(lof_synth_detect_rate, 4),
            },
        },
    }
