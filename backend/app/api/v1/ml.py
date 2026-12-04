from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.v1.helpers import assert_battery_read_access, resolve_battery
from app.authentication.dependencies import get_current_user
from app.core.database import get_db
from app.ml.service import forecast_degradation, model_registry, predict_for_battery
from app.models.entities import MLPrediction, Profile

router = APIRouter(prefix="/api/v1/ml", tags=["Machine Learning"])


class PredictRequest(BaseModel):
    battery_id: str
    data_source: Optional[str] = None


@router.post("/predict/anomaly")
def predict_anomaly(
    payload: PredictRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, payload.battery_id)
    assert_battery_read_access(user, battery)
    return predict_for_battery(db, battery, "anomaly", payload.data_source)


@router.post("/predict/soh")
def predict_soh(
    payload: PredictRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, payload.battery_id)
    assert_battery_read_access(user, battery)
    return predict_for_battery(db, battery, "soh", payload.data_source)


@router.post("/predict/rul")
def predict_rul(
    payload: PredictRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, payload.battery_id)
    assert_battery_read_access(user, battery)
    return predict_for_battery(db, battery, "rul", payload.data_source)


@router.get("/models")
def list_models(user: Profile = Depends(get_current_user)):
    return {"models": model_registry.list_models_status()}


@router.get("/metrics")
def get_ml_metrics(user: Profile = Depends(get_current_user)):
    return model_registry.load_metrics()


@router.get("/dataset/info")
def get_dataset_info(user: Profile = Depends(get_current_user)):
    return model_registry.load_dataset_info()


@router.get("/model-comparison")
def get_model_comparison(user: Profile = Depends(get_current_user)):
    metrics = model_registry.load_metrics()
    return {
        "status": metrics.get("status", "ok" if "soh" in metrics or "rul" in metrics else "unavailable"),
        "comparisons": metrics.get("comparisons", {}),
        "selected_models": {
            k: metrics[k] for k in ("anomaly", "soh", "rul", "degradation") if k in metrics
        },
    }


@router.get("/predictions/{battery_id}")
def get_prediction_history(
    battery_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    rows = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id)
        .order_by(MLPrediction.prediction_timestamp.desc())
        .limit(limit)
        .all()
    )
    return rows


@router.get("/degradation/{battery_id}")
def get_degradation_forecast(
    battery_id: str,
    horizon_cycles: int = Query(default=50, ge=10, le=300),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return forecast_degradation(db, battery, horizon_cycles=horizon_cycles)
