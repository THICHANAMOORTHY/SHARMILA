from __future__ import annotations

import secrets
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.helpers import assert_battery_read_access, record_audit, resolve_battery
from app.authentication.dependencies import get_current_user, require_roles
from app.core.database import get_db
from app.integrity.service import get_integrity_service
from app.models.entities import Battery, BatteryMetric, BatterySpecification, Profile
from app.schemas.common import BatteryCreateRequest, BatteryOut, BatteryUpdateRequest

router = APIRouter(prefix="/api/v1/batteries", tags=["Batteries"])


@router.get("", response_model=List[BatteryOut])
def list_batteries(
    search: Optional[str] = Query(default=None),
    lifecycle_stage: Optional[str] = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Battery)
    if user.role == "ev_owner":
        q = q.filter(Battery.current_owner_id == user.id)
    elif user.role == "recycler":
        q = q.filter(Battery.lifecycle_stage.in_(["Retired", "Recycled", "Second-Life Assessment"]))

    if lifecycle_stage:
        q = q.filter(Battery.lifecycle_stage == lifecycle_stage)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            (Battery.battery_code.ilike(like))
            | (Battery.serial_number.ilike(like))
            | (Battery.rfid_uid.ilike(like))
        )

    return q.order_by(Battery.created_at.desc()).offset(skip).limit(limit).all()


@router.post("", response_model=BatteryOut, status_code=status.HTTP_201_CREATED)
def create_battery(
    payload: BatteryCreateRequest,
    user: Profile = Depends(require_roles("administrator", "manufacturer")),
    db: Session = Depends(get_db),
):
    if db.query(Battery).filter(Battery.battery_code == payload.battery_code).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Battery code already registered.")
    if db.query(Battery).filter(Battery.serial_number == payload.serial_number).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Serial number already registered.")
    if payload.rfid_uid and db.query(Battery).filter(Battery.rfid_uid == payload.rfid_uid).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="RFID UID already assigned to another battery.")

    battery = Battery(
        battery_code=payload.battery_code,
        serial_number=payload.serial_number,
        manufacturer_id=user.id,
        current_owner_id=user.id,
        rfid_uid=payload.rfid_uid,
        qr_public_token="BCPUB-" + secrets.token_hex(8).upper(),
        chemistry=payload.chemistry,
        nominal_voltage=payload.nominal_voltage,
        rated_capacity_ah=payload.rated_capacity_ah,
        series_cell_count=payload.series_cell_count,
        manufacturing_date=payload.manufacturing_date,
        lifecycle_stage=payload.lifecycle_stage,
        operational_status="normal",
    )
    db.add(battery)
    db.flush()

    if payload.specifications:
        db.add(BatterySpecification(battery_id=battery.id, **payload.specifications.model_dump()))
    else:
        db.add(
            BatterySpecification(
                battery_id=battery.id,
                specification_source="Manufacturer specification document not provided at registration.",
            )
        )

    integrity = get_integrity_service()
    integrity.hash_and_stage_lifecycle_event(
        db=db,
        battery_id=battery.id,
        event_type="BATTERY_REGISTERED",
        previous_stage=None,
        new_stage=battery.lifecycle_stage,
        performed_by=user.id,
        event_payload={
            "battery_code": battery.battery_code,
            "serial_number": battery.serial_number,
            "chemistry": battery.chemistry,
            "nominal_voltage": battery.nominal_voltage,
            "rated_capacity_ah": battery.rated_capacity_ah,
        },
    )
    record_audit(db, user.id, "BATTERY_CREATED", "battery", str(battery.id), {"battery_code": battery.battery_code})
    db.commit()
    db.refresh(battery)
    return battery


@router.get("/{battery_id}", response_model=BatteryOut)
def get_battery(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return battery


@router.patch("/{battery_id}", response_model=BatteryOut)
def update_battery(
    battery_id: str,
    payload: BatteryUpdateRequest,
    user: Profile = Depends(require_roles("administrator", "manufacturer", "service_centre")),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    if payload.rfid_uid is not None:
        conflict = db.query(Battery).filter(Battery.rfid_uid == payload.rfid_uid, Battery.id != battery.id).first()
        if conflict:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="RFID UID already assigned to another battery.")
        battery.rfid_uid = payload.rfid_uid
    if payload.operational_status is not None:
        battery.operational_status = payload.operational_status
    if payload.specifications is not None:
        spec = db.query(BatterySpecification).filter(BatterySpecification.battery_id == battery.id).first()
        if spec is None:
            spec = BatterySpecification(battery_id=battery.id)
            db.add(spec)
        for k, v in payload.specifications.model_dump(exclude_unset=True).items():
            setattr(spec, k, v)

    record_audit(db, user.id, "BATTERY_UPDATED", "battery", str(battery.id))
    db.commit()
    db.refresh(battery)
    return battery


@router.get("/{battery_id}/metrics")
def get_battery_metrics(
    battery_id: str,
    data_source: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    q = db.query(BatteryMetric).filter(BatteryMetric.battery_id == battery.id)
    if data_source and data_source != "all":
        q = q.filter(BatteryMetric.data_source == data_source)
    rows = q.order_by(BatteryMetric.timestamp.desc()).limit(limit).all()
    return {
        "battery_id": str(battery.id),
        "battery_code": battery.battery_code,
        "latest": rows[0] if rows else None,
        "history": list(reversed(rows)),
    }
