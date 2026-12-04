from __future__ import annotations

import time
from collections import defaultdict
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import (
    admin_reports,
    batteries,
    lifecycle,
    ml,
    operations,
    passport,
    simulator,
    telemetry,
    ws,
)
from app.authentication import dev_seed
from app.authentication import router as auth_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, check_db_health, engine
from app.core.logging_config import get_logger, setup_logging
from app.iot import router as iot_router
from app.ml.service import model_registry
from app.services.websocket_hub import ws_hub

settings = get_settings()
setup_logging(settings.LOG_LEVEL)
logger = get_logger("batterychain.main")

_RATE_BUCKET: dict[str, list[float]] = defaultdict(list)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure local tables exist in local_dev mode; in production/Supabase use Alembic or schema.sql
    if settings.database_backend_label == "sqlite_local_dev":
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if settings.APP_ENV != "production" and settings.DEV_AUTH_MODE:
            dev_seed.seed_development_environment(db)
    finally:
        db.close()
    logger.info(
        f"BatteryChain AI backend started (db={settings.database_backend_label}, auth={settings.auth_provider_label})"
    )
    yield


app = FastAPI(
    title="BatteryChain AI API",
    description="AI-Enabled EV Battery Lifecycle Tracking and Secure Monitoring System Using IoT and Blockchain",
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path.startswith("/api/"):
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = _RATE_BUCKET[client_ip]
        _RATE_BUCKET[client_ip] = [t for t in bucket if now - t < 60.0]
        if len(_RATE_BUCKET[client_ip]) >= settings.RATE_LIMIT_PER_MINUTE:
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please slow down."})
        _RATE_BUCKET[client_ip].append(now)
    return await call_next(request)


@app.get("/health", tags=["System"])
def health():
    return {"status": "ok", "service": "batterychain-ai-backend", "timestamp_utc": datetime.now(timezone.utc).isoformat()}


@app.get("/ready", tags=["System"])
def ready():
    db_ok = check_db_health()
    return {
        "ready": db_ok,
        "database_connected": db_ok,
        "database_backend": settings.database_backend_label,
        "auth_provider": settings.auth_provider_label,
    }


@app.get("/api/v1/system/status", tags=["System"])
def system_status():
    db_ok = check_db_health()
    models_status = model_registry.list_models_status()
    return {
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "database_connected": db_ok,
        "database_backend": settings.database_backend_label,
        "supabase_configured": settings.supabase_configured,
        "auth_provider": settings.auth_provider_label,
        "blockchain_enabled": False,
        "blockchain_notice": "Blockchain verification not enabled.",
        "email_provider": settings.EMAIL_PROVIDER,
        "active_ws_subscribers": ws_hub.active_subscriber_count(),
        "ml_models": models_status,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


app.include_router(auth_router.router)
app.include_router(batteries.router)
app.include_router(iot_router.router)
app.include_router(telemetry.router)
app.include_router(passport.router)
app.include_router(lifecycle.router)
app.include_router(ml.router)
app.include_router(operations.router)
app.include_router(simulator.router)
app.include_router(admin_reports.router)
app.include_router(ws.router)
