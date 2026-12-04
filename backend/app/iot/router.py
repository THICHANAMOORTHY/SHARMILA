from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.analytics.engine import compute_instantaneous_power_w, update_battery_analytics_for_telemetry
from app.api.v1.helpers import record_audit, resolve_battery
from app.authentication.dependencies import authenticate_device_or_simulator, get_current_user, require_roles
from app.authentication.security import hash_api_credential
from app.core.database import get_db
from app.models.entities import Battery, Device, Profile, Telemetry
from app.notifications.service import evaluate_telemetry_rules
from app.schemas.common import (
    DeviceOut,
    DeviceRegisterRequest,
    DeviceRegisterResponse,
    HeartbeatIn,
    RfidScanIn,
    TelemetryIn,
)
from app.services.websocket_hub import ws_hub

router = APIRouter(prefix="/api/v1/iot", tags=["IoT & Devices"])

OFFLINE_THRESHOLD_SEC = 30


def _validate_telemetry_timestamp(ts: datetime) -> None:
    now = datetime.now(timezone.utc)
    ts_utc = ts.astimezone(timezone.utc)
    if ts_utc > now + timedelta(minutes=5):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Telemetry timestamp cannot be more than 5 minutes in the future.",
        )


def _ingest_single_point(
    db: Session,
    payload: TelemetryIn,
    auth_device: Optional[Device],
    data_source: str,
) -> dict:
    _validate_telemetry_timestamp(payload.timestamp)
    battery = resolve_battery(db, payload.battery_id)

    target_device = auth_device
    if target_device is None:
        target_device = db.query(Device).filter(Device.device_code == payload.device_id).first()

    if target_device is not None and target_device.battery_id is not None and target_device.battery_id != battery.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authenticated device is not authorized for the specified battery.",
        )

    dup_q = db.query(Telemetry).filter(Telemetry.message_id == payload.message_id)
    if target_device is not None:
        dup_q = dup_q.filter(Telemetry.device_id == target_device.id)
    if dup_q.first() is not None:
        return {"status": "duplicate_ignored", "duplicate": True, "message_id": payload.message_id}

    power_w = compute_instantaneous_power_w(payload.voltage_v, payload.current_a)

    tel = Telemetry(
        battery_id=battery.id,
        device_id=target_device.id if target_device else None,
        message_id=payload.message_id,
        timestamp=payload.timestamp.astimezone(timezone.utc),
        voltage_v=payload.voltage_v,
        current_a=payload.current_a,
        battery_temperature_c=payload.battery_temperature_c,
        ambient_temperature_c=payload.ambient_temperature_c,
        humidity_percent=payload.humidity_percent,
        power_w=power_w,
        motor_status=payload.motor_status,
        data_source=data_source,
        sensor_status=payload.sensor_status,
        simulation_session_id=payload.simulation_session_id,
    )
    db.add(tel)
    db.flush()

    if target_device is not None:
        target_device.last_seen = datetime.now(timezone.utc)
        target_device.connection_status = "degraded" if payload.sensor_status in ("fault", "degraded") else "online"

    metric = update_battery_analytics_for_telemetry(
        db=db,
        battery=battery,
        new_point=tel,
        initial_soc_hint=payload.initial_soc_hint,
    )
    alerts = evaluate_telemetry_rules(db=db, battery=battery, telemetry=tel, metric=metric)
    db.flush()

    return {
        "status": "ingested",
        "duplicate": False,
        "telemetry": tel,
        "metric": metric,
        "alerts": alerts,
        "battery": battery,
    }


@router.post("/telemetry")
async def ingest_telemetry(
    payload: TelemetryIn,
    auth_info: tuple[Optional[Device], str] = Depends(authenticate_device_or_simulator),
    db: Session = Depends(get_db),
):
    device, data_source = auth_info
    res = _ingest_single_point(db, payload, device, data_source)
    db.commit()

    if not res["duplicate"]:
        tel: Telemetry = res["telemetry"]
        metric = res["metric"]
        battery: Battery = res["battery"]
        await ws_hub.broadcast(
            str(battery.id),
            "telemetry_update",
            {
                "id": str(tel.id),
                "timestamp": tel.timestamp.isoformat(),
                "voltage_v": tel.voltage_v,
                "current_a": tel.current_a,
                "power_w": tel.power_w,
                "battery_temperature_c": tel.battery_temperature_c,
                "ambient_temperature_c": tel.ambient_temperature_c,
                "humidity_percent": tel.humidity_percent,
                "soc_percent": tel.soc_percent,
                "motor_status": tel.motor_status,
                "sensor_status": tel.sensor_status,
                "data_source": tel.data_source,
                "energy_consumed_wh": metric.energy_consumed_wh,
                "energy_charged_wh": metric.energy_charged_wh,
                "equivalent_full_cycles": metric.equivalent_full_cycles,
                "connection_status": "online",
            },
        )
        for alert in res["alerts"]:
            await ws_hub.broadcast(
                str(battery.id),
                "alert_created",
                {
                    "id": str(alert.id),
                    "alert_type": alert.alert_type,
                    "severity": alert.severity,
                    "message": alert.message,
                    "source": alert.source,
                },
            )
        return {
            "status": "ingested",
            "duplicate": False,
            "telemetry_id": str(tel.id),
            "data_source": tel.data_source,
            "soc_percent": tel.soc_percent,
            "alerts_triggered": len(res["alerts"]),
        }

    return res


@router.post("/telemetry/batch")
async def ingest_telemetry_batch(
    payload: List[TelemetryIn],
    auth_info: tuple[Optional[Device], str] = Depends(authenticate_device_or_simulator),
    db: Session = Depends(get_db),
):
    if len(payload) > 200:
        raise HTTPException(status_code=400, detail="Batch size cannot exceed 200 points.")
    device, data_source = auth_info
    ingested = 0
    duplicates = 0
    last_battery_id = None
    last_tel = None

    for item in payload:
        res = _ingest_single_point(db, item, device, data_source)
        if res["duplicate"]:
            duplicates += 1
        else:
            ingested += 1
            last_battery_id = str(res["battery"].id)
            last_tel = res["telemetry"]
    db.commit()

    if last_battery_id and last_tel:
        await ws_hub.broadcast(
            last_battery_id,
            "telemetry_batch_ingested",
            {"ingested": ingested, "latest_timestamp": last_tel.timestamp.isoformat(), "data_source": data_source},
        )
    return {"ingested": ingested, "duplicates_ignored": duplicates, "data_source": data_source}


@router.post("/heartbeat")
async def device_heartbeat(
    payload: HeartbeatIn,
    auth_info: tuple[Optional[Device], str] = Depends(authenticate_device_or_simulator),
    db: Session = Depends(get_db),
):
    auth_device, data_source = auth_info
    device = auth_device or db.query(Device).filter(Device.device_code == payload.device_id).first()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found.")
    device.last_seen = datetime.now(timezone.utc)
    device.connection_status = "degraded" if payload.sensor_status in ("fault", "degraded") else "online"
    if payload.firmware_version:
        device.firmware_version = payload.firmware_version
    db.commit()
    if device.battery_id:
        await ws_hub.broadcast(
            str(device.battery_id),
            "connection_status",
            {"device_code": device.device_code, "connection_status": device.connection_status, "data_source": data_source},
        )
    return {"status": "ok", "device_code": device.device_code, "connection_status": device.connection_status}


@router.post("/rfid/scan")
def rfid_scan(
    payload: RfidScanIn,
    user: Optional[Profile] = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = db.query(Battery).filter(Battery.rfid_uid == payload.rfid_uid.strip()).first()
    record_audit(
        db,
        user.id if user else None,
        "RFID_SCANNED",
        "rfid",
        payload.rfid_uid,
        {"matched_battery": battery.battery_code if battery else None},
    )
    db.commit()
    if battery is None:
        return {
            "matched": False,
            "rfid_uid": payload.rfid_uid,
            "action": "registration_available",
            "security_notice": "125 kHz RFID UID is an identification convenience, not cryptographic proof of authenticity.",
        }
    return {
        "matched": True,
        "rfid_uid": payload.rfid_uid,
        "battery_id": str(battery.id),
        "battery_code": battery.battery_code,
        "lifecycle_stage": battery.lifecycle_stage,
        "qr_public_token": battery.qr_public_token,
        "security_notice": "125 kHz RFID UID is an identification convenience, not cryptographic proof of authenticity.",
    }


@router.get("/config/{device_id}")
def get_device_config(
    device_id: str,
    auth_info: tuple[Optional[Device], str] = Depends(authenticate_device_or_simulator),
    db: Session = Depends(get_db),
):
    auth_device, _ = auth_info
    device = db.query(Device).filter(Device.device_code == device_id).first()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found.")
    if auth_device and auth_device.id != device.id:
        raise HTTPException(status_code=403, detail="Cannot access configuration for another device.")
    battery = db.query(Battery).filter(Battery.id == device.battery_id).first() if device.battery_id else None
    return {
        "device_code": device.device_code,
        "battery_code": battery.battery_code if battery else None,
        "sampling_interval_sec": device.sampling_interval_sec,
        "firmware_version": device.firmware_version,
        "server_time_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/devices", response_model=List[DeviceOut])
def list_devices(
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    devices = db.query(Device).order_by(Device.created_at.desc()).all()
    now = datetime.now(timezone.utc)
    for d in devices:
        if d.last_seen:
            ls = d.last_seen.replace(tzinfo=timezone.utc) if d.last_seen.tzinfo is None else d.last_seen
            if (now - ls).total_seconds() > OFFLINE_THRESHOLD_SEC and d.connection_status == "online":
                d.connection_status = "offline"
    db.commit()
    return devices


@router.post("/devices", response_model=DeviceRegisterResponse, status_code=status.HTTP_201_CREATED)
def register_device(
    payload: DeviceRegisterRequest,
    user: Profile = Depends(require_roles("administrator", "manufacturer")),
    db: Session = Depends(get_db),
):
    if db.query(Device).filter(Device.device_code == payload.device_code).first():
        raise HTTPException(status_code=409, detail="Device code already registered.")
    raw_key = "bcdev_" + secrets.token_urlsafe(24)
    device = Device(
        device_code=payload.device_code,
        battery_id=payload.battery_id,
        firmware_version=payload.firmware_version,
        credential_hash=hash_api_credential(raw_key),
        device_kind=payload.device_kind,
        sampling_interval_sec=payload.sampling_interval_sec,
        connection_status="offline",
    )
    db.add(device)
    record_audit(db, user.id, "DEVICE_REGISTERED", "device", payload.device_code)
    db.commit()
    db.refresh(device)
    return DeviceRegisterResponse(device=DeviceOut.model_validate(device), device_api_key=raw_key)


@router.post("/devices/{device_id}/rotate-key")
def rotate_device_key(
    device_id: str,
    user: Profile = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.device_code == device_id).first()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found.")
    new_key = "bcdev_" + secrets.token_urlsafe(24)
    device.credential_hash = hash_api_credential(new_key)
    record_audit(db, user.id, "DEVICE_KEY_ROTATED", "device", device.device_code)
    db.commit()
    return {"device_code": device.device_code, "device_api_key": new_key}


@router.get("/devices/{device_id}/status")
def get_device_status(
    device_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    device = db.query(Device).filter(Device.device_code == device_id).first()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found.")
    now = datetime.now(timezone.utc)
    status_val = device.connection_status
    if device.last_seen:
        ls = device.last_seen.replace(tzinfo=timezone.utc) if device.last_seen.tzinfo is None else device.last_seen
        if (now - ls).total_seconds() > OFFLINE_THRESHOLD_SEC:
            status_val = "offline"
    return {
        "device_code": device.device_code,
        "battery_id": str(device.battery_id) if device.battery_id else None,
        "connection_status": status_val,
        "last_seen": device.last_seen,
        "sampling_interval_sec": device.sampling_interval_sec,
        "firmware_version": device.firmware_version,
    }
