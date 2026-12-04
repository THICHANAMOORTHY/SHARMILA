from __future__ import annotations

import io
import qrcode
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.v1.helpers import assert_battery_read_access, resolve_battery
from app.authentication.dependencies import get_current_user
from app.core.database import get_db
from app.integrity.service import get_integrity_service
from app.ml.service import compute_maintenance_advisory
from app.models.entities import (
    Battery,
    BatteryMetric,
    LifecycleEvent,
    MLPrediction,
    MaintenanceRecord,
    OwnershipTransfer,
    Profile,
    RecyclingRecord,
    SecondLifeAssessment,
)

router = APIRouter(tags=["Digital Battery Passport"])


@router.get("/api/v1/passport/{battery_id}")
def get_private_passport(
    battery_id: str,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)

    mfg = db.query(Profile).filter(Profile.id == battery.manufacturer_id).first() if battery.manufacturer_id else None
    owner = db.query(Profile).filter(Profile.id == battery.current_owner_id).first() if battery.current_owner_id else None
    latest_metric = (
        db.query(BatteryMetric)
        .filter(BatteryMetric.battery_id == battery.id)
        .order_by(BatteryMetric.timestamp.desc())
        .first()
    )
    latest_maint = (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.battery_id == battery.id)
        .order_by(MaintenanceRecord.inspection_date.desc())
        .all()
    )
    latest_rul = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "rul")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )
    latest_soh_pred = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "soh")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )
    sl = (
        db.query(SecondLifeAssessment)
        .filter(SecondLifeAssessment.battery_id == battery.id)
        .order_by(SecondLifeAssessment.assessment_date.desc())
        .first()
    )
    rec = (
        db.query(RecyclingRecord)
        .filter(RecyclingRecord.battery_id == battery.id)
        .order_by(RecyclingRecord.recycling_date.desc())
        .first()
    )
    transfers = (
        db.query(OwnershipTransfer)
        .filter(OwnershipTransfer.battery_id == battery.id)
        .order_by(OwnershipTransfer.initiated_at.desc())
        .all()
    )
    integrity = get_integrity_service().get_integrity_summary(db, battery.id)
    advisory = compute_maintenance_advisory(db, battery)

    return {
        "passport_scope": "private",
        "battery_id": str(battery.id),
        "battery_code": battery.battery_code,
        "serial_number": battery.serial_number,
        "qr_public_token": battery.qr_public_token,
        "rfid_uid": battery.rfid_uid,
        "manufacturer": {"name": mfg.full_name, "organization": mfg.organization} if mfg else None,
        "current_owner": {"name": owner.full_name, "email": owner.email, "organization": owner.organization} if owner else None,
        "chemistry": battery.chemistry,
        "nominal_voltage": battery.nominal_voltage,
        "rated_capacity_ah": battery.rated_capacity_ah,
        "series_cell_count": battery.series_cell_count,
        "manufacturing_date": battery.manufacturing_date,
        "lifecycle_stage": battery.lifecycle_stage,
        "operational_status": battery.operational_status,
        "latest_measured_soh": latest_maint[0].measured_soh if latest_maint else None,
        "latest_predicted_soh": latest_soh_pred.prediction_value if latest_soh_pred else None,
        "estimated_rul_cycles": latest_rul.prediction_value if latest_rul else None,
        "equivalent_full_cycles": latest_metric.equivalent_full_cycles if latest_metric else 0.0,
        "maintenance_assessment": advisory,
        "service_history": latest_maint,
        "ownership_history": transfers,
        "second_life_assessment": sl,
        "recycling_status": rec,
        "integrity": integrity,
        "last_updated": battery.updated_at,
    }


@router.get("/api/v1/public/passport/{token}")
def get_public_passport(token: str, db: Session = Depends(get_db)):
    """
    Unauthenticated public Digital Battery Passport.
    Strictly excludes owner PII, emails, internal device credentials, and confidential service notes.
    """
    battery = db.query(Battery).filter(Battery.qr_public_token == token).first()
    if battery is None:
        raise HTTPException(status_code=404, detail="Public battery passport not found.")

    mfg = db.query(Profile).filter(Profile.id == battery.manufacturer_id).first() if battery.manufacturer_id else None
    latest_maint = (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.battery_id == battery.id, MaintenanceRecord.measured_soh.isnot(None))
        .order_by(MaintenanceRecord.inspection_date.desc())
        .first()
    )
    latest_soh_pred = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "soh")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )
    latest_rul = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id, MLPrediction.prediction_type == "rul")
        .order_by(MLPrediction.prediction_timestamp.desc())
        .first()
    )
    sl = (
        db.query(SecondLifeAssessment)
        .filter(SecondLifeAssessment.battery_id == battery.id)
        .order_by(SecondLifeAssessment.assessment_date.desc())
        .first()
    )
    rec = (
        db.query(RecyclingRecord)
        .filter(RecyclingRecord.battery_id == battery.id)
        .order_by(RecyclingRecord.recycling_date.desc())
        .first()
    )
    events_count = db.query(LifecycleEvent).filter(LifecycleEvent.battery_id == battery.id).count()

    return {
        "passport_scope": "public",
        "battery_code": battery.battery_code,
        "manufacturer_organization": mfg.organization if mfg else "Registered Manufacturer",
        "chemistry": battery.chemistry,
        "nominal_voltage": battery.nominal_voltage,
        "rated_capacity_ah": battery.rated_capacity_ah,
        "series_cell_count": battery.series_cell_count,
        "manufacturing_date": battery.manufacturing_date,
        "lifecycle_stage": battery.lifecycle_stage,
        "operational_status": battery.operational_status,
        "latest_soh_percent": latest_maint.measured_soh if latest_maint else (latest_soh_pred.prediction_value if latest_soh_pred else None),
        "estimated_rul_cycles": latest_rul.prediction_value if latest_rul else None,
        "second_life_status": sl.recommended_application if sl else "Not assessed",
        "recycling_status": rec.processing_status if rec else "Not recycled",
        "lifecycle_event_count": events_count,
        "blockchain_status": "Blockchain verification not enabled.",
        "last_updated": battery.updated_at,
    }


@router.get("/api/v1/passport/{battery_id}/qr")
def get_battery_qr_png(
    battery_id: str,
    request: Request,
    frontend_origin: str = Query(default="http://localhost:5173"),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, battery_id)
    assert_battery_read_access(user, battery)
    passport_url = f"{frontend_origin.rstrip('/')}/passport/public/{battery.qr_public_token}"

    qr = qrcode.QRCode(version=2, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=3)
    qr.add_data(passport_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0B1120", back_color="#FFFFFF")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="image/png",
        headers={"Content-Disposition": f'attachment; filename="{battery.battery_code}_passport_qr.png"'},
    )
