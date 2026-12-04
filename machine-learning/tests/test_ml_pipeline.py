from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ML_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ML_DIR.parent / "backend"
for p in (str(ML_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from preprocessing.pipeline import FEATURE_NAMES, build_cycle_dataset, split_by_battery  # noqa: E402
from app.ml.service import model_registry  # noqa: E402


def test_processed_dataset_and_no_battery_leakage():
    df = build_cycle_dataset()
    assert len(df) > 100
    for col in FEATURE_NAMES + ["soh_percent", "battery_id"]:
        assert col in df.columns
    train_df, test_df = split_by_battery(df, test_fraction=0.25, seed=42)
    overlap = set(train_df["battery_id"]).intersection(set(test_df["battery_id"]))
    assert len(overlap) == 0


def test_model_manifest_checksum_and_trusted_loading():
    manifest = model_registry.load_manifest()
    assert manifest is not None
    for key in ("anomaly", "soh", "rul", "degradation"):
        artifact, info = model_registry.get_model_artifact(key)
        assert artifact is not None, f"Failed to load {key}: {info}"


def test_inference_shape_and_schema():
    artifact, info = model_registry.get_model_artifact("soh")
    assert artifact is not None
    feat_names = info["meta"]["feature_names"]
    assert feat_names == FEATURE_NAMES
    sample = np.array([[3.55, 2.75, 4.18, 1.43, 0.95, 0.12, 31.0, 38.0, 9.0, 45.0, 290.0]])
    pred = float(artifact.predict(sample)[0])
    assert 30.0 <= pred <= 120.0
