from __future__ import annotations

import uuid
from typing import Any, Dict, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.entities import AuditLog, Battery, Profile


def resolve_battery(db: Session, battery_id_or_code: str) -> Battery:
    battery: Optional[Battery] = None
    try:
        uid = uuid.UUID(battery_id_or_code)
        battery = db.query(Battery).filter(Battery.id == uid).first()
    except ValueError:
        battery = db.query(Battery).filter(Battery.battery_code == battery_id_or_code).first()

    if battery is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Battery '{battery_id_or_code}' not found.")
    return battery


def assert_battery_read_access(user: Profile, battery: Battery) -> None:
    if user.role in ("administrator", "manufacturer", "distributor", "service_centre", "recycler"):
        return
    if user.role == "ev_owner" and battery.current_owner_id == user.id:
        return
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this battery.")


def record_audit(
    db: Session,
    actor_id: Optional[uuid.UUID],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    db.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_json=metadata or {},
        )
    )
