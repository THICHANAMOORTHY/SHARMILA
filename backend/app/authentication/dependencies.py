from __future__ import annotations

import uuid
from typing import Callable, Iterable, Optional

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.authentication.security import decode_and_verify_token, verify_api_credential
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Device, Profile

bearer_scheme = HTTPBearer(auto_error=False)


def _resolve_profile_from_claims(db: Session, claims: dict) -> Profile:
    sub = claims.get("sub")
    email = claims.get("email")
    profile: Optional[Profile] = None

    if sub:
        try:
            sub_uuid = uuid.UUID(str(sub))
            profile = (
                db.query(Profile)
                .filter((Profile.auth_user_id == sub_uuid) | (Profile.id == sub_uuid))
                .first()
            )
        except ValueError:
            profile = None

    if profile is None and email:
        profile = db.query(Profile).filter(Profile.email == email).first()

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user profile not found. Complete registration or contact administrator.",
        )

    if profile.account_status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account status '{profile.account_status}' is not permitted to access this resource.",
        )
    return profile


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Profile:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer authentication token.",
        )
    try:
        claims = decode_and_verify_token(credentials.credentials)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has expired.")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=f"Invalid token: {exc}")

    return _resolve_profile_from_claims(db, claims)


def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[Profile]:
    if credentials is None or not credentials.credentials:
        return None
    try:
        claims = decode_and_verify_token(credentials.credentials)
        return _resolve_profile_from_claims(db, claims)
    except Exception:
        return None


def require_roles(*allowed_roles: str) -> Callable[[Profile], Profile]:
    allowed = set(allowed_roles)

    def _checker(user: Profile = Depends(get_current_user)) -> Profile:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not authorized for this action.",
            )
        return user

    return _checker


def authenticate_device_or_simulator(
    x_device_code: Optional[str] = Header(default=None, alias="X-Device-Code"),
    x_device_key: Optional[str] = Header(default=None, alias="X-Device-Key"),
    x_simulator_key: Optional[str] = Header(default=None, alias="X-Simulator-Key"),
    db: Session = Depends(get_db),
) -> tuple[Optional[Device], str]:
    """
    Determines data_source strictly from server-verified credentials.
    Returns (device_record_or_None, data_source).
    """
    settings = get_settings()

    if x_device_code and x_device_key:
        device = db.query(Device).filter(Device.device_code == x_device_code).first()
        if device is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unknown device code.")
        if not verify_api_credential(x_device_key, device.credential_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid device credentials.")
        source = "simulator" if device.device_kind == "simulator" else "hardware"
        return device, source

    if x_simulator_key:
        if x_simulator_key != settings.SIMULATOR_API_KEY:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid simulator key.")
        sim_device = db.query(Device).filter(Device.device_kind == "simulator").first()
        return sim_device, "simulator"

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Device or simulator authentication headers required.",
    )
