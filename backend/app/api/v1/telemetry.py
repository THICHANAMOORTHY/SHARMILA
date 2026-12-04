from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics.engine import summarize_telemetry_window
from app.api.v1.helpers import assert_battery_read_access, resolve_battery
from app.authentication.dependencies import get_current_user
from app.core.database import get_db
from app.models.entities import BatteryMetric, Profile, Telemetry
from app.schemas.common import TelemetryOut

router = APIRouter(prefix="/api/v1/telemetry", tags=["Telemetry"])


@router.get("/{battery_id}/latest")
def get_latest_telemetry(
    battery_id: str,
    data_source: Optional[str] = Query(default=None),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    q = db.query(Telemetry).filter(Telemetry.battery_id == battery.id)
    if data_source and data_source != "all":
        q = q.filter(Telemetry.data_source == data_source)
    latest = q.order_by(Telemetry.timestamp.desc()).first()

    mq = db.query(BatteryMetric).filter(BatteryMetric.battery_id == battery.id)
    if data_source and data_source != "all":
        mq = mq.filter(BatteryMetric.data_source == data_source)
    metric = mq.order_by(BatteryMetric.timestamp.desc()).first()

    return {
        "battery_id": str(battery.id),
        "battery_code": battery.battery_code,
        "telemetry": TelemetryOut.model_validate(latest) if latest else None,
        "metrics": metric,
        "stale": (
            (datetime.now(timezone.utc) - (latest.timestamp.replace(tzinfo=timezone.utc) if latest.timestamp.tzinfo is None else latest.timestamp)).total_seconds() > 30
            if latest
            else True
        ),
    }


@router.get("/{battery_id}/history", response_model=List[TelemetryOut])
def get_telemetry_history(
    battery_id: str,
    data_source: Optional[str] = Query(default=None),
    range_preset: Optional[str] = Query(default=None, description="15m | 1h | 24h | 7d"),
    start: Optional[datetime] = Query(default=None),
    end: Optional[datetime] = Query(default=None),
    limit: int = Query(default=300, ge=1, le=2000),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)

    q = db.query(Telemetry).filter(Telemetry.battery_id == battery.id)
    if data_source and data_source != "all":
        q = q.filter(Telemetry.data_source == data_source)

    now = datetime.now(timezone.utc)
    preset_map = {
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
    }
    if range_preset in preset_map and start is None:
        start = now - preset_map[range_preset]

    if start is not None:
        q = q.filter(Telemetry.timestamp >= start)
    if end is not None:
        q = q.filter(Telemetry.timestamp <= end)

    rows = q.order_by(Telemetry.timestamp.desc()).limit(limit).all()
    return list(reversed(rows))


@router.get("/{battery_id}/summary")
def get_telemetry_summary(
    battery_id: str,
    data_source: Optional[str] = Query(default=None),
    limit: int = Query(default=500, ge=1, le=2000),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    q = db.query(Telemetry).filter(Telemetry.battery_id == battery.id)
    if data_source and data_source != "all":
        q = q.filter(Telemetry.data_source == data_source)
    rows = q.order_by(Telemetry.timestamp.desc()).limit(limit).all()
    return summarize_telemetry_window(rows, battery)
