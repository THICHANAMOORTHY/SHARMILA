from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.analytics.engine import compute_measured_soh
from app.api.v1.helpers import assert_battery_read_access, record_audit, resolve_battery
from app.authentication.dependencies import get_current_user, require_roles
from app.core.database import get_db
from app.integrity.service import compute_record_hash, get_integrity_service
from app.ml.service import compute_maintenance_advisory
from app.models.entities import (
    Alert,
    Battery,
    MLPrediction,
    MaintenanceRecord,
    NotificationPreference,
    Profile,
    RecyclingRecord,
    SecondLifeAssessment,
)
from app.schemas.common import (
    AlertOut,
    MaintenanceRecordCreateRequest,
    MaintenanceRecordOut,
    NotificationPrefUpdate,
    RecyclingRecordCreateRequest,
    RecyclingRecordOut,
    SecondLifeAssessmentCreateRequest,
    SecondLifeAssessmentOut,
)
from app.services.websocket_hub import ws_hub

router = APIRouter(tags=["Maintenance, Alerts, Second-Life & Recycling"])


# --- Maintenance ---
@router.get("/api/v1/maintenance/{battery_id}", response_model=List[MaintenanceRecordOut])
def list_maintenance_records(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.battery_id == battery.id)
        .order_by(MaintenanceRecord.inspection_date.desc())
        .all()
    )


@router.post("/api/v1/maintenance/records", response_model=MaintenanceRecordOut, status_code=status.HTTP_201_CREATED)
async def create_maintenance_record(
    payload: MaintenanceRecordCreateRequest,
    user: Profile = Depends(require_roles("administrator", "service_centre")),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, str(payload.battery_id))
    measured_soh = compute_measured_soh(payload.measured_capacity_ah, battery.rated_capacity_ah)
    rec_hash = compute_record_hash(
        "maintenance_record",
        {
            "battery_id": str(battery.id),
            "service_centre_id": str(user.id),
            "issue_description": payload.issue_description,
            "measured_capacity_ah": payload.measured_capacity_ah,
            "measured_soh": measured_soh,
            "action_taken": payload.action_taken,
        },
    )
    record = MaintenanceRecord(
        battery_id=battery.id,
        service_centre_id=user.id,
        issue_description=payload.issue_description,
        measured_capacity_ah=payload.measured_capacity_ah,
        measured_soh=measured_soh,
        action_taken=payload.action_taken,
        recommendation=payload.recommendation,
        next_service_date=payload.next_service_date,
        record_hash=rec_hash,
    )
    db.add(record)
    get_integrity_service().hash_and_stage_lifecycle_event(
        db=db,
        battery_id=battery.id,
        event_type="MAINTENANCE_RECORDED",
        previous_stage=battery.lifecycle_stage,
        new_stage=battery.lifecycle_stage,
        performed_by=user.id,
        event_payload={"measured_soh": measured_soh, "action_taken": payload.action_taken, "record_hash": rec_hash},
    )
    record_audit(db, user.id, "MAINTENANCE_CREATED", "battery", str(battery.id), {"measured_soh": measured_soh})
    db.commit()
    db.refresh(record)

    await ws_hub.broadcast(str(battery.id), "maintenance_updated", {"measured_soh": measured_soh, "action_taken": payload.action_taken})
    return record


@router.get("/api/v1/maintenance/recommendations/{battery_id}")
def get_maintenance_recommendations(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return compute_maintenance_advisory(db, battery)


# --- Alerts & Notification Preferences ---
@router.get("/api/v1/alerts", response_model=List[AlertOut])
def list_alerts(
    battery_id: Optional[str] = Query(default=None),
    alert_status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Alert)
    if battery_id:
        bat = resolve_battery(db, battery_id)
        assert_battery_read_access(user, bat)
        q = q.filter(Alert.battery_id == bat.id)
    elif user.role == "ev_owner":
        owned_ids = [b.id for b in db.query(Battery).filter(Battery.current_owner_id == user.id).all()]
        q = q.filter(Alert.battery_id.in_(owned_ids))

    if alert_status:
        q = q.filter(Alert.alert_status == alert_status)
    if severity:
        q = q.filter(Alert.severity == severity)
    return q.order_by(Alert.created_at.desc()).limit(limit).all()


@router.post("/api/v1/alerts/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(
    alert_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    bat = resolve_battery(db, str(alert.battery_id))
    assert_battery_read_access(user, bat)
    alert.alert_status = "acknowledged"
    alert.acknowledged_by = user.id
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert


@router.post("/api/v1/alerts/{alert_id}/resolve", response_model=AlertOut)
def resolve_alert(
    alert_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    bat = resolve_battery(db, str(alert.battery_id))
    assert_battery_read_access(user, bat)
    alert.alert_status = "resolved"
    alert.resolved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert


@router.get("/api/v1/notifications/preferences")
def get_notification_preferences(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    if pref is None:
        pref = NotificationPreference(user_id=user.id, email_enabled=True, dashboard_enabled=True, minimum_severity="warning")
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


@router.put("/api/v1/notifications/preferences")
def update_notification_preferences(
    payload: NotificationPrefUpdate,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == user.id).first()
    if pref is None:
        pref = NotificationPreference(user_id=user.id)
        db.add(pref)
    pref.email_enabled = payload.email_enabled
    pref.dashboard_enabled = payload.dashboard_enabled
    pref.minimum_severity = payload.minimum_severity
    db.commit()
    db.refresh(pref)
    return pref


# --- Second-Life Assessment ---
@router.get("/api/v1/second-life/{battery_id}", response_model=List[SecondLifeAssessmentOut])
def list_second_life_assessments(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return (
        db.query(SecondLifeAssessment)
        .filter(SecondLifeAssessment.battery_id == battery.id)
        .order_by(SecondLifeAssessment.assessment_date.desc())
        .all()
    )


@router.post("/api/v1/second-life/assessments", response_model=SecondLifeAssessmentOut, status_code=status.HTTP_201_CREATED)
def create_second_life_assessment(
    payload: SecondLifeAssessmentCreateRequest,
    user: Profile = Depends(require_roles("administrator", "service_centre", "recycler")),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, str(payload.battery_id))
    latest_soh_pred = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "soh")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )
    assessment = SecondLifeAssessment(
        battery_id=battery.id,
        assessor_id=user.id,
        measured_soh=payload.measured_soh,
        predicted_soh=latest_soh_pred.prediction_value if latest_soh_pred else None,
        inspection_result=payload.inspection_result,
        risk_factors=payload.risk_factors,
        recommended_application=payload.recommended_application,
        assessment_status=payload.assessment_status,
        notes=payload.notes,
    )
    db.add(assessment)
    get_integrity_service().hash_and_stage_lifecycle_event(
        db=db,
        battery_id=battery.id,
        event_type="SECOND_LIFE_ASSESSED",
        previous_stage=battery.lifecycle_stage,
        new_stage=battery.lifecycle_stage,
        performed_by=user.id,
        event_payload={
            "recommended_application": payload.recommended_application,
            "assessment_status": payload.assessment_status,
            "advisory_only": True,
        },
    )
    record_audit(db, user.id, "SECOND_LIFE_ASSESSED", "battery", str(battery.id))
    db.commit()
    db.refresh(assessment)
    return assessment


# --- Recycling ---
@router.get("/api/v1/recycling/{battery_id}", response_model=List[RecyclingRecordOut])
def list_recycling_records(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    return (
        db.query(RecyclingRecord)
        .filter(RecyclingRecord.battery_id == battery.id)
        .order_by(RecyclingRecord.recycling_date.desc())
        .all()
    )


@router.post("/api/v1/recycling/records", response_model=RecyclingRecordOut, status_code=status.HTTP_201_CREATED)
def create_recycling_record(
    payload: RecyclingRecordCreateRequest,
    user: Profile = Depends(require_roles("administrator", "recycler")),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, str(payload.battery_id))
    rec_hash = compute_record_hash(
        "recycling_record",
        {
            "battery_id": str(battery.id),
            "recycler_id": str(user.id),
            "processing_status": payload.processing_status,
            "notes": payload.notes,
        },
    )
    rec = RecyclingRecord(
        battery_id=battery.id,
        recycler_id=user.id,
        processing_status=payload.processing_status,
        notes=payload.notes,
        record_hash=rec_hash,
    )
    db.add(rec)
    prev_stage = battery.lifecycle_stage
    if payload.processing_status == "completed":
        battery.lifecycle_stage = "Recycled"
        battery.operational_status = "recycled"

    get_integrity_service().hash_and_stage_lifecycle_event(
        db=db,
        battery_id=battery.id,
        event_type="RECYCLING_RECORDED",
        previous_stage=prev_stage,
        new_stage=battery.lifecycle_stage,
        performed_by=user.id,
        event_payload={"processing_status": payload.processing_status, "record_hash": rec_hash},
    )
    record_audit(db, user.id, "RECYCLING_RECORDED", "battery", str(battery.id), {"status": payload.processing_status})
    db.commit()
    db.refresh(rec)
    return rec
