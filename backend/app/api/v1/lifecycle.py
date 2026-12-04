from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.helpers import assert_battery_read_access, record_audit, resolve_battery
from app.authentication.dependencies import get_current_user
from app.core.database import get_db
from app.integrity.service import get_integrity_service
from app.lifecycle.state_machine import validate_stage_transition
from app.models.entities import Battery, LifecycleEvent, OwnershipTransfer, Profile
from app.notifications.service import create_alert_with_dedup
from app.schemas.common import (
    LifecycleEventCreateRequest,
    LifecycleEventOut,
    OwnershipTransferOut,
    OwnershipTransferRequest,
)
from app.services.websocket_hub import ws_hub

router = APIRouter(tags=["Lifecycle & Ownership"])


@router.get("/api/v1/lifecycle/{battery_id}", response_model=List[LifecycleEventOut])
def get_lifecycle_events(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return (
        db.query(LifecycleEvent)
        .filter(LifecycleEvent.battery_id == battery.id)
        .order_by(LifecycleEvent.event_timestamp.desc())
        .all()
    )


@router.post("/api/v1/lifecycle/{battery_id}/events", response_model=LifecycleEventOut, status_code=status.HTTP_201_CREATED)
async def transition_lifecycle_stage(
    battery_id: str,
    payload: LifecycleEventCreateRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)

    try:
        validate_stage_transition(battery.lifecycle_stage, payload.new_stage, user.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))

    prev_stage = battery.lifecycle_stage
    battery.lifecycle_stage = payload.new_stage
    if payload.new_stage == "Under Maintenance":
        battery.operational_status = "maintenance"
    elif payload.new_stage in ("In Operation", "Returned to Operation", "Second-Life Operation"):
        battery.operational_status = "normal"
    elif payload.new_stage == "Retired":
        battery.operational_status = "retired"
    elif payload.new_stage == "Recycled":
        battery.operational_status = "recycled"

    integrity = get_integrity_service()
    ev = integrity.hash_and_stage_lifecycle_event(
        db=db,
        battery_id=battery.id,
        event_type="STAGE_TRANSITION",
        previous_stage=prev_stage,
        new_stage=payload.new_stage,
        performed_by=user.id,
        event_payload={"notes": payload.notes, **payload.metadata},
    )
    create_alert_with_dedup(
        db,
        battery.id,
        "LIFECYCLE_UPDATE",
        "info",
        f"Battery {battery.battery_code} transitioned from '{prev_stage}' to '{payload.new_stage}'.",
        "system",
    )
    record_audit(db, user.id, "LIFECYCLE_TRANSITION", "battery", str(battery.id), {"from": prev_stage, "to": payload.new_stage})
    db.commit()
    db.refresh(ev)

    await ws_hub.broadcast(str(battery.id), "lifecycle_updated", {"previous_stage": prev_stage, "new_stage": payload.new_stage})
    return ev


@router.get("/api/v1/ownership/transfers", response_model=List[OwnershipTransferOut])
def list_ownership_transfers(
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(OwnershipTransfer)
    if user.role != "administrator":
        q = q.filter(
            (OwnershipTransfer.previous_owner_id == user.id)
            | (OwnershipTransfer.proposed_owner_id == user.id)
            | (OwnershipTransfer.initiated_by == user.id)
        )
    return q.order_by(OwnershipTransfer.initiated_at.desc()).all()


@router.post("/api/v1/ownership/transfer", response_model=OwnershipTransferOut, status_code=status.HTTP_201_CREATED)
def initiate_ownership_transfer(
    payload: OwnershipTransferRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, str(payload.battery_id))
    if user.role != "administrator" and battery.current_owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the current authorized owner or an administrator can initiate ownership transfer.")

    recipient = db.query(Profile).filter(Profile.email == payload.proposed_owner_email.lower()).first()
    if recipient is None or recipient.account_status != "active":
        raise HTTPException(status_code=404, detail="Active recipient profile not found.")
    if recipient.id == battery.current_owner_id:
        raise HTTPException(status_code=400, detail="Recipient is already the current owner.")

    pending = (
        db.query(OwnershipTransfer)
        .filter(OwnershipTransfer.battery_id == battery.id, OwnershipTransfer.transfer_status == "pending")
        .first()
    )
    if pending:
        raise HTTPException(status_code=409, detail="An active pending ownership transfer already exists for this battery.")

    transfer = OwnershipTransfer(
        battery_id=battery.id,
        previous_owner_id=battery.current_owner_id or user.id,
        proposed_owner_id=recipient.id,
        initiated_by=user.id,
        transfer_status="pending",
    )
    db.add(transfer)
    create_alert_with_dedup(
        db,
        battery.id,
        "OWNERSHIP_TRANSFER_REQUEST",
        "info",
        f"Ownership transfer initiated for {battery.battery_code} to {recipient.email}.",
        "system",
    )
    record_audit(db, user.id, "OWNERSHIP_TRANSFER_INITIATED", "battery", str(battery.id), {"to": recipient.email})
    db.commit()
    db.refresh(transfer)
    return transfer


@router.post("/api/v1/ownership/{transfer_id}/accept", response_model=OwnershipTransferOut)
def accept_ownership_transfer(
    transfer_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    transfer = db.query(OwnershipTransfer).filter(OwnershipTransfer.id == transfer_id).first()
    if transfer is None:
        raise HTTPException(status_code=404, detail="Ownership transfer not found.")
    if transfer.transfer_status != "pending":
        raise HTTPException(status_code=400, detail=f"Transfer is already '{transfer.transfer_status}'.")
    if user.role != "administrator" and transfer.proposed_owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the proposed recipient can accept this transfer.")

    battery = db.query(Battery).filter(Battery.id == transfer.battery_id).first()
    if battery is None:
        raise HTTPException(status_code=404, detail="Battery not found.")

    recipient = db.query(Profile).filter(Profile.id == transfer.proposed_owner_id).first()
    prev_stage = battery.lifecycle_stage
    new_stage = prev_stage
    if recipient and recipient.role == "distributor" and prev_stage == "Manufactured":
        new_stage = "In Distribution"
    elif recipient and recipient.role == "ev_owner" and prev_stage in ("Manufactured", "In Distribution"):
        new_stage = "Assigned to EV Owner"

    transfer.transfer_status = "accepted"
    transfer.accepted_at = datetime.now(timezone.utc)
    battery.current_owner_id = transfer.proposed_owner_id
    battery.lifecycle_stage = new_stage

    integrity = get_integrity_service()
    integrity.hash_and_stage_lifecycle_event(
        db=db,
        battery_id=battery.id,
        event_type="OWNERSHIP_TRANSFERRED",
        previous_stage=prev_stage,
        new_stage=new_stage,
        performed_by=user.id,
        event_payload={
            "transfer_id": str(transfer.id),
            "previous_owner_id": str(transfer.previous_owner_id),
            "new_owner_id": str(transfer.proposed_owner_id),
        },
    )
    record_audit(db, user.id, "OWNERSHIP_TRANSFER_ACCEPTED", "ownership_transfer", str(transfer.id))
    db.commit()
    db.refresh(transfer)
    return transfer


@router.post("/api/v1/ownership/{transfer_id}/reject", response_model=OwnershipTransferOut)
def reject_ownership_transfer(
    transfer_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    transfer = db.query(OwnershipTransfer).filter(OwnershipTransfer.id == transfer_id).first()
    if transfer is None:
        raise HTTPException(status_code=404, detail="Ownership transfer not found.")
    if transfer.transfer_status != "pending":
        raise HTTPException(status_code=400, detail=f"Transfer is already '{transfer.transfer_status}'.")
    if user.role != "administrator" and transfer.proposed_owner_id != user.id:
        raise HTTPException(status_code=403, detail="Only the proposed recipient can reject this transfer.")

    transfer.transfer_status = "rejected"
    transfer.rejected_at = datetime.now(timezone.utc)
    record_audit(db, user.id, "OWNERSHIP_TRANSFER_REJECTED", "ownership_transfer", str(transfer.id))
    db.commit()
    db.refresh(transfer)
    return transfer
