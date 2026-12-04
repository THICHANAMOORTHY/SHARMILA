from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
from jwt import PyJWKClient

from app.core.config import get_settings

VALID_ROLES = (
    "administrator",
    "manufacturer",
    "distributor",
    "ev_owner",
    "service_centre",
    "recycler",
)

_jwks_client: Optional[PyJWKClient] = None


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def hash_api_credential(raw_secret: str) -> str:
    return hashlib.sha256(raw_secret.encode("utf-8")).hexdigest()


def verify_api_credential(raw_secret: str, expected_hash: str) -> bool:
    return secrets.compare_digest(hash_api_credential(raw_secret), expected_hash)


def create_local_access_token(
    profile_id: str,
    email: str,
    role: str,
    expires_minutes: int = 480,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": profile_id,
        "email": email,
        "role_hint": role,  # Informational only; backend always resolves authoritative role from DB
        "iss": "batterychain-local-dev",
        "aud": "authenticated",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.LOCAL_JWT_SECRET, algorithm="HS256")


def decode_and_verify_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    if settings.supabase_configured:
        global _jwks_client
        jwks_url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        if _jwks_client is None:
            _jwks_client = PyJWKClient(jwks_url)
        signing_key = _jwks_client.get_signing_key_from_jwt(token)
        issuer = settings.JWT_ISSUER.strip() or f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
        return jwt.decode(
            token,
            signing_key.key,
            algorithms=["ES256", "RS256"],
            audience=settings.JWT_AUDIENCE or "authenticated",
            issuer=issuer,
        )

    if not settings.DEV_AUTH_MODE:
        raise jwt.InvalidTokenError("Authentication provider is not configured.")

    return jwt.decode(
        token,
        settings.LOCAL_JWT_SECRET,
        algorithms=["HS256"],
        audience="authenticated",
        issuer="batterychain-local-dev",
    )
