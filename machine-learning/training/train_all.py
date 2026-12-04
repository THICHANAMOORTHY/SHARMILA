from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import sklearn
import xgboost

ML_ROOT = Path(__file__).resolve().parents[1]
if str(ML_ROOT) not in sys.path:
    sys.path.insert(0, str(ML_ROOT))

from preprocessing.pipeline import FEATURE_NAMES, build_cycle_dataset  # noqa: E402
from training.train_anomaly import train_anomaly_model  # noqa: E402
from training.train_degradation import train_degradation_model  # noqa: E402
from training.train_rul import train_rul_model  # noqa: E402
from training.train_soh import train_soh_model  # noqa: E402


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_all(seed: int = 42, rebuild_dataset: bool = False) -> dict:
    models_dir = ML_ROOT / "models"
    models_dir.mkdir(parents=True, exist_ok=True)

    print("1. Building clean cycle dataset from NASA battery files...")
    df = build_cycle_dataset(force_rebuild=rebuild_dataset)
    print(f"   Processed {len(df)} discharge cycles across {df['battery_id'].nunique()} batteries.")

    print("2. Training Anomaly Detection model...")
    anom_res = train_anomaly_model(df, models_dir, seed=seed)

    print("3. Training State of Health (SOH) model...")
    soh_res = train_soh_model(df, models_dir, seed=seed)

    print("4. Training Remaining Useful Life (RUL) model...")
    rul_res = train_rul_model(df, models_dir, seed=seed)

    print("5. Training Degradation Forecasting model...")
    deg_res = train_degradation_model(df, models_dir, seed=seed)

    ts = datetime.now(timezone.utc).isoformat()
    limitations_2s = [
        "Trained on 1S 2.0Ah NASA 18650 laboratory cells; 2S 7.4V pack voltage is divided by series_cell_count for average cell voltage approximation and cannot detect cell imbalance.",
        "Physical prototype validation requires dedicated field ageing data.",
    ]

    manifest = {
        "dataset_name": "patrickfleith/nasa-battery-dataset",
        "dataset_version": "v2",
        "training_timestamp": ts,
        "random_seed": seed,
        "software_versions": {
            "scikit_learn": sklearn.__version__,
            "xgboost": xgboost.__version__,
        },
        "models": {
            "anomaly": {
                "model_name": "BatteryChain Anomaly Detector",
                "algorithm": anom_res["selected_model"],
                "model_version": "1.0.0",
                "artifact_file": anom_res["artifact_file"],
                "artifact_checksum": sha256_file(models_dir / anom_res["artifact_file"]),
                "feature_names": anom_res["feature_names"],
                "limitations": [anom_res["metrics"]["evaluation_limitation"]] + limitations_2s,
            },
            "soh": {
                "model_name": "BatteryChain SOH Estimator",
                "algorithm": soh_res["selected_model"],
                "model_version": "1.0.0",
                "artifact_file": soh_res["artifact_file"],
                "artifact_checksum": sha256_file(models_dir / soh_res["artifact_file"]),
                "feature_names": soh_res["feature_names"],
                "limitations": limitations_2s,
            },
            "rul": {
                "model_name": "BatteryChain RUL Predictor",
                "algorithm": rul_res["selected_model"],
                "model_version": "1.0.0",
                "artifact_file": rul_res["artifact_file"],
                "artifact_checksum": sha256_file(models_dir / rul_res["artifact_file"]),
                "feature_names": rul_res["feature_names"],
                "limitations": [rul_res["eol_definition"]] + limitations_2s,
            },
            "degradation": {
                "model_name": "BatteryChain Degradation Forecaster",
                "algorithm": deg_res["selected_model"],
                "model_version": "1.0.0",
                "artifact_file": deg_res["artifact_file"],
                "artifact_checksum": sha256_file(models_dir / deg_res["artifact_file"]),
                "feature_names": deg_res["feature_names"],
                "limitations": limitations_2s,
            },
        },
    }

    metrics = {
        "training_timestamp": ts,
        "dataset_cycles": int(len(df)),
        "dataset_batteries": int(df["battery_id"].nunique()),
        "anomaly": anom_res["metrics"],
        "soh": soh_res["metrics"],
        "rul": rul_res["metrics"],
        "degradation": deg_res["metrics"],
        "comparisons": {
            "anomaly": anom_res["comparison"],
            "soh": soh_res["comparison"],
            "rul": rul_res["comparison"],
            "degradation": deg_res["comparison"],
        },
    }

    feature_schema = {
        "features": FEATURE_NAMES,
        "units": {
            "avg_voltage_per_cell": "V",
            "min_voltage_per_cell": "V",
            "max_voltage_per_cell": "V",
            "voltage_range_per_cell": "V",
            "c_rate_mean": "1/h (|I| / rated_capacity_ah)",
            "current_std_a": "A",
            "avg_temperature_c": "degC",
            "max_temperature_c": "degC",
            "temperature_rise_c": "degC",
            "equivalent_full_cycles": "cycles",
            "energy_throughput_wh": "Wh",
        },
    }

    (models_dir / "model_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (models_dir / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (models_dir / "feature_schema.json").write_text(json.dumps(feature_schema, indent=2), encoding="utf-8")
    print("Training complete. Manifest, metrics, and models saved to machine-learning/models/.")
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rebuild", action="store_true")
    args = parser.parse_args()
    res = run_all(seed=args.seed, rebuild_dataset=args.rebuild)
    print(json.dumps(res, indent=2))
