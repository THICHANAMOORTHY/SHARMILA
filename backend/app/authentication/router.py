from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.authentication.dependencies import get_current_user
from app.authentication.dev_seed import DEV_ACCOUNTS
from app.authentication.security import (
    create_local_access_token,
    hash_password,
    verify_password,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import AuditLog, NotificationPreference, Profile
from app.schemas.common import (
    AuthTokenResponse,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileOut,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
)

router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])

# In-memory short-lived dev reset tokens (never used when Supabase Auth is active)
_LOCAL_RESET_TOKENS: Dict[str, tuple[str, datetime]] = {}


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.supabase_configured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supabase Auth is active. Authenticate via Supabase client SDK and send the Supabase JWT.",
        )
    if not settings.DEV_AUTH_MODE:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication not configured.")

    profile = db.query(Profile).filter(Profile.email == payload.email.lower()).first()
    if not profile or not profile.password_hash or not verify_password(payload.password, profile.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    if profile.account_status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is not active.")

    token = create_local_access_token(str(profile.id), profile.email, profile.role)
    db.add(AuditLog(actor_id=profile.id, action="USER_LOGIN", resource_type="profile", resource_id=str(profile.id)))
    db.commit()
    return AuthTokenResponse(access_token=token, auth_provider="local_dev_jwt", user=ProfileOut.model_validate(profile))


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    email_norm = payload.email.lower()
    if db.query(Profile).filter(Profile.email == email_norm).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    if settings.supabase_configured:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use Supabase Auth sign-up flow when Supabase is configured.",
        )

    # Self-registration always assigns non-privileged 'ev_owner' role
    profile = Profile(
        full_name=payload.full_name,
        email=email_norm,
        organization=payload.organization,
        role="ev_owner",
        account_status="active",
        password_hash=hash_password(payload.password),
    )
    db.add(profile)
    db.flush()
    db.add(NotificationPreference(user_id=profile.id, email_enabled=True, dashboard_enabled=True, minimum_severity="warning"))
    db.add(AuditLog(actor_id=profile.id, action="USER_REGISTERED", resource_type="profile", resource_id=str(profile.id)))
    db.commit()
    db.refresh(profile)

    token = create_local_access_token(str(profile.id), profile.email, profile.role)
    return AuthTokenResponse(access_token=token, auth_provider="local_dev_jwt", user=ProfileOut.model_validate(profile))


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.supabase_configured:
        return {"message": "Use Supabase password recovery flow."}

    profile = db.query(Profile).filter(Profile.email == payload.email.lower()).first()
    response = {"message": "If an account exists for that email, a password reset instruction has been issued."}
    if profile and settings.DEV_AUTH_MODE and settings.APP_ENV != "production":
        token = secrets.token_urlsafe(24)
        _LOCAL_RESET_TOKENS[token] = (profile.email, datetime.now(timezone.utc) + timedelta(minutes=30))
        response["dev_reset_token"] = token
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if settings.supabase_configured:
        raise HTTPException(status_code=400, detail="Use Supabase Auth password update flow.")

    entry = _LOCAL_RESET_TOKENS.pop(payload.token, None)
    if not entry or entry[1] < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Invalid or expired password reset token.")

    profile = db.query(Profile).filter(Profile.email == entry[0]).first()
    if not profile:
        raise HTTPException(status_code=404, detail="Profile not found.")
    profile.password_hash = hash_password(payload.new_password)
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/logout")
def logout(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    db.add(AuditLog(actor_id=user.id, action="USER_LOGOUT", resource_type="profile", resource_id=str(user.id)))
    db.commit()
    return {"message": "Logged out."}


@router.get("/me", response_model=ProfileOut)
def get_me(user: Profile = Depends(get_current_user)):
    return user


@router.patch("/me", response_model=ProfileOut)
def update_me(
    payload: ProfileUpdateRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.organization is not None:
        user.organization = payload.organization
    db.commit()
    db.refresh(user)
    return user


@router.get("/dev-accounts")
def list_dev_accounts():
    """Lists demo roles/emails ONLY when local dev mode is active (never in production)."""
    settings = get_settings()
    if settings.APP_ENV == "production" or not settings.DEV_AUTH_MODE or settings.supabase_configured:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available.")
    return {
        "auth_provider": "local_dev_jwt",
        "accounts": [
            {"full_name": name, "email": email, "organization": org, "role": role}
            for name, email, org, role in DEV_ACCOUNTS
        ],
    }
