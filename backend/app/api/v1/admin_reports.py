from __future__ import annotations

import uuid
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.v1.helpers import assert_battery_read_access, record_audit, resolve_battery
from app.authentication.dependencies import get_current_user, require_roles
from app.authentication.security import hash_password
from app.core.database import get_db
from app.models.entities import AuditLog, NotificationPreference, Profile, Report
from app.reports.service import generate_report_file
from app.schemas.common import (
    AdminCreateUserRequest,
    AdminUserUpdateRequest,
    ProfileOut,
    ReportGenerateRequest,
)

router = APIRouter(tags=["Reports & Administration"])


# --- Reports ---
@router.post("/api/v1/reports/generate", status_code=status.HTTP_201_CREATED)
def generate_report(
    payload: ReportGenerateRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, str(payload.battery_id)) if payload.battery_id else None
    if battery:
        assert_battery_read_access(user, battery)

    rep = generate_report_file(
        db=db,
        report_type=payload.report_type,
        file_format=payload.file_format,
        generated_by_id=user.id,
        battery=battery,
        data_source=payload.data_source or "all",
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    record_audit(db, user.id, "REPORT_GENERATED", "report", str(rep.id), {"type": payload.report_type, "format": payload.file_format})
    db.commit()
    return {
        "id": str(rep.id),
        "report_type": rep.report_type,
        "file_format": rep.file_format,
        "report_status": rep.report_status,
        "created_at": rep.created_at,
        "download_url": f"/api/v1/reports/{rep.id}/download",
    }


@router.get("/api/v1/reports")
def list_reports(
    limit: int = Query(default=50, ge=1, le=200),
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Report)
    if user.role == "ev_owner":
        q = q.filter(Report.generated_by == user.id)
    rows = q.order_by(Report.created_at.desc()).limit(limit).all()
    return [
        {
            "id": str(r.id),
            "battery_id": str(r.battery_id) if r.battery_id else None,
            "report_type": r.report_type,
            "file_format": r.file_format,
            "report_status": r.report_status,
            "created_at": r.created_at,
            "download_url": f"/api/v1/reports/{r.id}/download",
        }
        for r in rows
    ]


@router.get("/api/v1/reports/{report_id}/download")
def download_report(
    report_id: uuid.UUID,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rep = db.query(Report).filter(Report.id == report_id).first()
    if rep is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    if rep.battery_id:
        bat = resolve_battery(db, str(rep.battery_id))
        assert_battery_read_access(user, bat)
    elif user.role != "administrator" and rep.generated_by != user.id:
        raise HTTPException(status_code=403, detail="Not authorized to download this report.")

    path = Path(rep.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Report file missing from storage.")

    media_type = "text/csv" if rep.file_format == "csv" else "application/pdf"
    return FileResponse(path=str(path), media_type=media_type, filename=path.name)


# --- Administration ---
@router.get("/api/v1/admin/users", response_model=List[ProfileOut])
def admin_list_users(
    user: Profile = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    return db.query(Profile).order_by(Profile.created_at.desc()).all()


@router.post("/api/v1/admin/users", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminCreateUserRequest,
    user: Profile = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    email_norm = payload.email.lower()
    if db.query(Profile).filter(Profile.email == email_norm).first():
        raise HTTPException(status_code=409, detail="Email already exists.")
    prof = Profile(
        full_name=payload.full_name,
        email=email_norm,
        organization=payload.organization,
        role=payload.role,
        account_status="active",
        password_hash=hash_password(payload.password),
    )
    db.add(prof)
    db.flush()
    db.add(NotificationPreference(user_id=prof.id))
    record_audit(db, user.id, "ADMIN_USER_CREATED", "profile", str(prof.id), {"role": payload.role})
    db.commit()
    db.refresh(prof)
    return prof


@router.patch("/api/v1/admin/users/{user_id}", response_model=ProfileOut)
def admin_update_user(
    user_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    user: Profile = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    target = db.query(Profile).filter(Profile.id == user_id).first()
    if target is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if payload.role is not None:
        target.role = payload.role
    if payload.account_status is not None:
        target.account_status = payload.account_status
    if payload.organization is not None:
        target.organization = payload.organization
    record_audit(db, user.id, "ADMIN_USER_UPDATED", "profile", str(target.id), payload.model_dump(exclude_unset=True))
    db.commit()
    db.refresh(target)
    return target


@router.get("/api/v1/admin/audit-logs")
def admin_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    user: Profile = Depends(require_roles("administrator")),
    db: Session = Depends(get_db),
):
    rows = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit).all()
    return [
        {
            "id": str(r.id),
            "actor_id": str(r.actor_id) if r.actor_id else None,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "metadata": r.metadata_json,
            "timestamp": r.timestamp,
        }
        for r in rows
    ]
