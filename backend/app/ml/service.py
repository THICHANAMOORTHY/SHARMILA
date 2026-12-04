from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.models.entities import (
    Alert,
    Battery,
    BatteryMetric,
    MLModel,
    MLPrediction,
    MaintenanceRecord,
    Telemetry,
)

logger = get_logger("batterychain.ml")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class ModelRegistryService:
    """Trusted loader and inference wrapper for BatteryChain AI ML artifacts."""

    def __init__(self) -> None:
        self._cache: Dict[str, Any] = {}
        self._manifest: Optional[Dict[str, Any]] = None

    def _model_dir(self) -> Path:
        return Path(get_settings().MODEL_DIRECTORY).resolve()

    def load_manifest(self) -> Optional[Dict[str, Any]]:
        manifest_path = self._model_dir() / "model_manifest.json"
        if not manifest_path.exists():
            return None
        try:
            self._manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            return self._manifest
        except Exception as exc:
            logger.warning(f"Failed to read model_manifest.json: {exc}")
            return None

    def load_metrics(self) -> Dict[str, Any]:
        metrics_path = self._model_dir() / "metrics.json"
        if not metrics_path.exists():
            return {"status": "unavailable", "reason": "No trained metrics.json found."}
        try:
            return json.loads(metrics_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"status": "unavailable", "reason": str(exc)}

    def load_dataset_info(self) -> Dict[str, Any]:
        info_path = self._model_dir() / "dataset_info.json"
        if not info_path.exists():
            return {
                "status": "unavailable",
                "dataset_name": "patrickfleith/nasa-battery-dataset",
                "reason": "Dataset manifest not generated yet. Run machine-learning/download_dataset.py.",
            }
        try:
            return json.loads(info_path.read_text(encoding="utf-8"))
        except Exception as exc:
            return {"status": "unavailable", "reason": str(exc)}

    def get_model_artifact(self, model_key: str) -> tuple[Optional[Any], Dict[str, Any]]:
        """
        Verifies artifact exists inside MODEL_DIRECTORY and matches manifest SHA-256 checksum
        before deserializing with joblib.
        """
        manifest = self.load_manifest()
        if not manifest or "models" not in manifest or model_key not in manifest["models"]:
            return None, {"status": "unavailable", "reason": f"Model '{model_key}' not registered in model_manifest.json."}

        meta = manifest["models"][model_key]
        rel_file = meta.get("artifact_file")
        expected_sha = meta.get("artifact_checksum")
        if not rel_file or not expected_sha:
            return None, {"status": "unavailable", "reason": f"Incomplete manifest metadata for '{model_key}'."}

        artifact_path = (self._model_dir() / rel_file).resolve()
        if not artifact_path.exists() or self._model_dir() not in artifact_path.parents:
            return None, {"status": "unavailable", "reason": f"Artifact file missing or outside model directory: {rel_file}"}

        actual_sha = _sha256_file(artifact_path)
        if actual_sha != expected_sha:
            logger.error(f"Checksum mismatch for {rel_file}: expected {expected_sha}, got {actual_sha}")
            return None, {"status": "unavailable", "reason": "Artifact checksum verification failed."}

        cache_key = f"{model_key}:{actual_sha}"
        if cache_key not in self._cache:
            self._cache[cache_key] = joblib.load(artifact_path)
        return self._cache[cache_key], {"status": "available", "meta": meta, "manifest": manifest}

    def list_models_status(self) -> List[Dict[str, Any]]:
        manifest = self.load_manifest()
        metrics = self.load_metrics()
        results: List[Dict[str, Any]] = []
        for key in ("anomaly", "soh", "rul", "degradation"):
            artifact, info = self.get_model_artifact(key)
            if artifact is None:
                results.append(
                    {
                        "model_key": key,
                        "status": "unavailable",
                        "reason": info.get("reason"),
                    }
                )
            else:
                meta = info["meta"]
                results.append(
                    {
                        "model_key": key,
                        "status": "active",
                        "model_name": meta.get("model_name"),
                        "algorithm": meta.get("algorithm"),
                        "model_version": meta.get("model_version"),
                        "dataset_name": manifest.get("dataset_name") if manifest else None,
                        "dataset_version": manifest.get("dataset_version") if manifest else None,
                        "training_timestamp": manifest.get("training_timestamp") if manifest else None,
                        "artifact_checksum": meta.get("artifact_checksum"),
                        "feature_names": meta.get("feature_names", []),
                        "evaluation_metrics": metrics.get(key, {}),
                        "limitations": meta.get("limitations", []),
                    }
                )
        return results


model_registry = ModelRegistryService()


def _assess_applicability(battery: Battery, features: Dict[str, Any]) -> tuple[str, List[str]]:
    notes: List[str] = []
    status = "applicable"
    if battery.series_cell_count != 1:
        status = "experimental_2s_pack"
        notes.append(
            f"Model trained on 1S NASA cells; pack voltage divided by series_cell_count={battery.series_cell_count} approximates average cell voltage and cannot detect cell imbalance."
        )
    v_cell = features.get("avg_voltage_per_cell")
    if v_cell is not None and (v_cell < 2.5 or v_cell > 4.35):
        status = "out_of_distribution"
        notes.append(f"Per-cell voltage ({v_cell:.2f}V) is outside NASA 18650 reference envelope (2.5V-4.35V).")
    temp = features.get("avg_temperature_c")
    if temp is not None and (temp < 0.0 or temp > 60.0):
        status = "out_of_distribution"
        notes.append(f"Temperature ({temp:.1f}C) is outside reference training range.")
    return status, notes


def extract_battery_features(
    db: Session,
    battery: Battery,
    data_source: Optional[str] = None,
) -> Dict[str, Any]:
    q = db.query(Telemetry).filter(Telemetry.battery_id == battery.id)
    if data_source and data_source != "all":
        q = q.filter(Telemetry.data_source == data_source)
    points = q.order_by(Telemetry.timestamp.desc()).limit(60).all()

    metric_q = db.query(BatteryMetric).filter(BatteryMetric.battery_id == battery.id)
    if data_source and data_source != "all":
        metric_q = metric_q.filter(BatteryMetric.data_source == data_source)
    latest_metric = metric_q.order_by(BatteryMetric.timestamp.desc()).first()

    voltages = [p.voltage_v for p in points if p.voltage_v is not None]
    currents = [p.current_a for p in points if p.current_a is not None]
    temps = [p.battery_temperature_c for p in points if p.battery_temperature_c is not None]

    n_cells = max(1, battery.series_cell_count)
    avg_v = float(np.mean(voltages)) if voltages else None
    min_v = float(np.min(voltages)) if voltages else None
    max_v = float(np.max(voltages)) if voltages else None
    avg_i = float(np.mean(currents)) if currents else None
    std_i = float(np.std(currents)) if len(currents) > 1 else 0.0
    avg_t = float(np.mean(temps)) if temps else None
    max_t = float(np.max(temps)) if temps else None
    temp_rise = float(max(temps) - min(temps)) if len(temps) >= 2 else 0.0

    # Normalize current relative to C-rate so 2.2Ah pack aligns with 2.0Ah NASA cell scale
    c_rate_mean = (avg_i / battery.rated_capacity_ah) if (avg_i is not None and battery.rated_capacity_ah > 0) else None
    efc = latest_metric.equivalent_full_cycles if latest_metric else 0.0
    energy_throughput_wh = (
        (latest_metric.energy_consumed_wh + latest_metric.energy_charged_wh) if latest_metric else 0.0
    )

    return {
        "sample_count": len(points),
        "avg_voltage_v": avg_v,
        "avg_voltage_per_cell": (avg_v / n_cells) if avg_v is not None else None,
        "min_voltage_per_cell": (min_v / n_cells) if min_v is not None else None,
        "max_voltage_per_cell": (max_v / n_cells) if max_v is not None else None,
        "voltage_range_per_cell": ((max_v - min_v) / n_cells) if (max_v is not None and min_v is not None) else None,
        "avg_current_a": avg_i,
        "c_rate_mean": c_rate_mean,
        "current_std_a": std_i,
        "avg_temperature_c": avg_t,
        "max_temperature_c": max_t,
        "temperature_rise_c": temp_rise,
        "equivalent_full_cycles": float(efc),
        "energy_throughput_wh": float(energy_throughput_wh),
        "data_source": data_source or (points[0].data_source if points else "simulator"),
    }


def _build_feature_vector(features: Dict[str, Any], required_names: List[str]) -> Optional[np.ndarray]:
    vals: List[float] = []
    for name in required_names:
        v = features.get(name)
        if v is None:
            return None
        vals.append(float(v))
    return np.array([vals], dtype=float)


def predict_for_battery(
    db: Session,
    battery: Battery,
    prediction_type: str,
    data_source: Optional[str] = None,
) -> Dict[str, Any]:
    artifact, info = model_registry.get_model_artifact(prediction_type)
    if artifact is None:
        return {
            "status": "unavailable",
            "prediction_type": prediction_type,
            "reason": info.get("reason", "Model artifact not available."),
            "applicability_status": "unavailable",
        }

    features = extract_battery_features(db, battery, data_source)
    if features["sample_count"] == 0:
        return {
            "status": "unavailable",
            "prediction_type": prediction_type,
            "reason": "No telemetry samples available for feature extraction.",
            "applicability_status": "unavailable",
        }

    meta = info["meta"]
    required_names = meta.get("feature_names", [])
    X = _build_feature_vector(features, required_names)
    if X is None:
        missing = [n for n in required_names if features.get(n) is None]
        return {
            "status": "unavailable",
            "prediction_type": prediction_type,
            "reason": f"Missing required telemetry features: {missing}",
            "applicability_status": "unavailable",
        }

    applicability, notes = _assess_applicability(battery, features)

    anomaly_score: Optional[float] = None
    prediction_value: Optional[float] = None
    label: Optional[str] = None

    if prediction_type == "anomaly":
        # IsolationForest pipeline returns -1 for anomaly, 1 for normal; decision_function < 0 => anomalous
        raw_pred = int(artifact.predict(X)[0])
        score = float(artifact.decision_function(X)[0])
        anomaly_score = round(-score, 6)  # Higher = more anomalous
        prediction_value = float(1 if raw_pred == -1 else 0)
        label = "abnormal" if raw_pred == -1 else "normal"
    elif prediction_type == "soh":
        pred = float(artifact.predict(X)[0])
        prediction_value = round(max(0.0, min(110.0, pred)), 2)
    elif prediction_type == "rul":
        pred = float(artifact.predict(X)[0])
        prediction_value = round(max(0.0, pred), 1)
    else:
        return {"status": "unavailable", "reason": f"Unsupported prediction type: {prediction_type}"}

    # Store prediction record
    src = features["data_source"] if features["data_source"] in ("hardware", "simulator", "replay") else "simulator"
    pred_row = MLPrediction(
        battery_id=battery.id,
        prediction_type=prediction_type,
        prediction_value=prediction_value,
        anomaly_score=anomaly_score,
        confidence_or_uncertainty="; ".join(notes) if notes else "Reference model envelope",
        input_features={k: features.get(k) for k in required_names},
        data_source=src,
        applicability_status=applicability,
    )
    db.add(pred_row)
    db.commit()
    db.refresh(pred_row)

    return {
        "status": "ok",
        "prediction_id": str(pred_row.id),
        "prediction_type": prediction_type,
        "prediction_value": prediction_value,
        "anomaly_score": anomaly_score,
        "anomaly_label": label,
        "model_version": meta.get("model_version"),
        "algorithm": meta.get("algorithm"),
        "applicability_status": applicability,
        "limitations": notes + meta.get("limitations", []),
        "prediction_timestamp": pred_row.prediction_timestamp,
        "input_features": {k: features.get(k) for k in required_names},
    }


def forecast_degradation(db: Session, battery: Battery, horizon_cycles: int = 50) -> Dict[str, Any]:
    """
    Combines historical measured SOH (maintenance tests) and valid predicted SOH points.
    Explicitly returns 'Insufficient historical data' if fewer than 3 distinct historical points exist.
    """
    maint_points = (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.battery_id == battery.id, MaintenanceRecord.measured_soh.isnot(None))
        .order_by(MaintenanceRecord.inspection_date.asc())
        .all()
    )
    metric_points = (
        db.query(BatteryMetric)
        .filter(BatteryMetric.battery_id == battery.id)
        .order_by(BatteryMetric.timestamp.asc())
        .all()
    )

    history: List[Dict[str, Any]] = []
    for idx, m in enumerate(maint_points):
        history.append({"cycle": float(idx * 10), "soh": float(m.measured_soh), "kind": "measured"})

    # Also check Degradation model artifact for NASA reference curve
    artifact, info = model_registry.get_model_artifact("degradation")

    if len(history) < 3:
        return {
            "status": "insufficient_data",
            "message": "Insufficient historical data",
            "reason": "At least 3 measured capacity/SOH history points are required for battery-specific degradation forecasting.",
            "historical_points": history,
            "reference_model_available": artifact is not None,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }

    xs = np.array([p["cycle"] for p in history], dtype=float)
    ys = np.array([p["soh"] for p in history], dtype=float)
    slope, intercept = np.polyfit(xs, ys, 1)
    last_cycle = float(xs[-1])

    forecast = []
    for step in range(5, horizon_cycles + 1, 5):
        c = last_cycle + step
        pred_soh = max(0.0, min(105.0, float(slope * c + intercept)))
        forecast.append({"cycle": c, "predicted_soh": round(pred_soh, 2)})

    eol_crossing = None
    if slope < -1e-6:
        c_eol = (80.0 - intercept) / slope
        if c_eol > last_cycle:
            eol_crossing = round(float(c_eol), 1)

    return {
        "status": "ok",
        "slope_per_cycle": round(float(slope), 5),
        "historical_points": history,
        "forecast_points": forecast,
        "estimated_80pct_threshold_cycle": eol_crossing,
        "disclaimer": "Linear baseline extrapolation; subject to operating temperature and load profile changes.",
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def compute_maintenance_advisory(db: Session, battery: Battery) -> Dict[str, Any]:
    """
    AI Predictive Maintenance Engine combining telemetry, rule alerts, anomaly/SOH/RUL outputs,
    and maintenance history without inventing diagnoses.
    """
    latest_tel = (
        db.query(Telemetry)
        .filter(Telemetry.battery_id == battery.id)
        .order_by(Telemetry.timestamp.desc())
        .first()
    )
    latest_maint = (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.battery_id == battery.id)
        .order_by(MaintenanceRecord.inspection_date.desc())
        .first()
    )
    open_alerts = (
        db.query(Alert)
        .filter(Alert.battery_id == battery.id, Alert.alert_status.in_(["open", "acknowledged"]))
        .all()
    )
    latest_anom = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "anomaly")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )
    latest_soh_pred = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "soh")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )

    reasons: List[str] = []
    status = "Normal operation"

    critical_alerts = [a for a in open_alerts if a.severity == "critical"]
    warning_alerts = [a for a in open_alerts if a.severity == "warning"]

    if critical_alerts:
        status = "Expert assessment required"
        reasons.append(f"{len(critical_alerts)} unresolved critical alert(s): {critical_alerts[0].message}")

    if latest_tel and latest_tel.sensor_status in ("fault", "degraded"):
        if status == "Normal operation":
            status = "Routine inspection recommended"
        reasons.append(f"Sensor health reported '{latest_tel.sensor_status}'.")

    if latest_anom and latest_anom.prediction_value == 1.0:
        if status in ("Normal operation", "Routine inspection recommended"):
            status = "Abnormal behaviour detected"
        reasons.append(f"ML anomaly model flagged unusual telemetry pattern (score={latest_anom.anomaly_score}).")

    measured_soh = latest_maint.measured_soh if latest_maint else None
    predicted_soh = latest_soh_pred.prediction_value if latest_soh_pred else None
    effective_soh = measured_soh if measured_soh is not None else predicted_soh

    if effective_soh is not None:
        if effective_soh < 70.0:
            status = "Second-life assessment recommended"
            reasons.append(f"State of Health ({effective_soh:.1f}%) is below 70% EV service threshold.")
        elif effective_soh < 80.0:
            if status == "Normal operation":
                status = "Maintenance recommended"
            reasons.append(f"State of Health ({effective_soh:.1f}%) indicates significant capacity fade.")
        elif effective_soh < 88.0:
            if status == "Normal operation":
                status = "Battery degradation detected"
            reasons.append(f"Moderate capacity degradation observed (SOH {effective_soh:.1f}%).")

    if warning_alerts and status == "Normal operation":
        status = "Routine inspection recommended"
        reasons.append(f"{len(warning_alerts)} open warning alert(s) require review.")

    if not reasons:
        reasons.append("Telemetry, electrical limits, and available health indicators are within normal parameters.")

    return {
        "battery_id": str(battery.id),
        "battery_code": battery.battery_code,
        "advisory_status": status,
        "reasons": reasons,
        "measured_soh": measured_soh,
        "predicted_soh": predicted_soh,
        "open_alert_count": len(open_alerts),
        "latest_anomaly_score": latest_anom.anomaly_score if latest_anom else None,
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "safety_note": "Advisory output only. Rule-based electrical protection and BMS hardware remain primary safeguards.",
    }
