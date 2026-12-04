from __future__ import annotations

import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from typing import List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.models.entities import (
    Alert,
    Battery,
    BatteryMetric,
    BatterySpecification,
    NotificationDelivery,
    NotificationPreference,
    Profile,
    Telemetry,
)

logger = get_logger("batterychain.notifications")

SEVERITY_RANK = {"info": 1, "warning": 2, "critical": 3}


def _send_email_message(recipient_email: str, subject: str, body: str) -> str:
    """
    Dispatches email via configured SMTP or logs to local console/outbox in local dev.
    Never sends real emails during automated test runs or when SMTP is unconfigured.
    """
    settings = get_settings()
    if settings.APP_ENV == "test" or settings.EMAIL_PROVIDER != "smtp" or not settings.SMTP_HOST:
        logger.info(
            "Local email delivery capture (SMTP not enabled)",
            extra={"extra_fields": {"recipient": recipient_email, "subject": subject}},
        )
        return "sent_local_console"

    try:
        msg = EmailMessage()
        msg["From"] = settings.EMAIL_FROM
        msg["To"] = recipient_email
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
            server.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return "sent"
    except Exception as exc:
        logger.warning(f"Email delivery failed: {exc}")
        return "failed"


def create_alert_with_dedup(
    db: Session,
    battery_id: uuid.UUID,
    alert_type: str,
    severity: str,
    message: str,
    source: str,
) -> Optional[Alert]:
    """
    Creates an alert unless an unresolved alert of the same (battery_id, alert_type, source)
    already exists within the cooldown window.
    Prevents repeated notifications for the same unresolved condition.
    """
    settings = get_settings()
    cooldown_cutoff = datetime.now(timezone.utc) - timedelta(seconds=settings.ALERT_COOLDOWN_SECONDS)

    existing = (
        db.query(Alert)
        .filter(
            Alert.battery_id == battery_id,
            Alert.alert_type == alert_type,
            Alert.source == source,
            Alert.alert_status.in_(["open", "acknowledged"]),
        )
        .order_by(Alert.created_at.desc())
        .first()
    )
    if existing is not None:
        created = existing.created_at.replace(tzinfo=timezone.utc) if existing.created_at.tzinfo is None else existing.created_at
        if created >= cooldown_cutoff or existing.alert_status == "open":
            return None

    alert = Alert(
        battery_id=battery_id,
        alert_type=alert_type,
        severity=severity,
        message=message,
        source=source,
        alert_status="open",
    )
    db.add(alert)
    db.flush()

    # Dispatch notifications according to preferences; isolate replay and simulated alerts from real emails
    battery = db.query(Battery).filter(Battery.id == battery_id).first()
    recipients = (
        db.query(Profile)
        .filter(
            Profile.account_status == "active",
            (Profile.role.in_(["administrator", "service_centre"]))
            | (Profile.id == (battery.current_owner_id if battery else None)),
        )
        .all()
    )

    for recipient in recipients:
        pref = db.query(NotificationPreference).filter(NotificationPreference.user_id == recipient.id).first()
        min_sev = pref.minimum_severity if pref else "warning"
        if SEVERITY_RANK.get(severity, 1) < SEVERITY_RANK.get(min_sev, 2):
            continue

        if pref is None or pref.dashboard_enabled:
            db.add(
                NotificationDelivery(
                    alert_id=alert.id,
                    recipient_id=recipient.id,
                    delivery_channel="dashboard",
                    delivery_status="sent",
                    delivered_at=datetime.now(timezone.utc),
                )
            )

        if (pref is None or pref.email_enabled) and source not in ("replay", "simulator"):
            status = _send_email_message(
                recipient.email,
                f"[BatteryChain AI][{severity.upper()}] {alert_type}",
                f"Battery: {battery.battery_code if battery else battery_id}\nSeverity: {severity}\nSource: {source}\nMessage: {message}",
            )
            db.add(
                NotificationDelivery(
                    alert_id=alert.id,
                    recipient_id=recipient.id,
                    delivery_channel="email",
                    delivery_status="sent" if status.startswith("sent") else "failed",
                    delivered_at=datetime.now(timezone.utc) if status.startswith("sent") else None,
                )
            )

    return alert


def evaluate_telemetry_rules(
    db: Session,
    battery: Battery,
    telemetry: Telemetry,
    metric: Optional[BatteryMetric] = None,
) -> List[Alert]:
    """
    Independent rule-based electrical & thermal monitoring.
    Uses configured battery_specifications when available without inventing undocumented limits.
    Replay telemetry never generates real alerts.
    """
    if telemetry.data_source == "replay":
        return []

    spec = db.query(BatterySpecification).filter(BatterySpecification.battery_id == battery.id).first()
    created: List[Alert] = []
    src = telemetry.data_source  # "hardware" or "simulator"

    if telemetry.sensor_status in ("fault", "degraded", "partial"):
        a = create_alert_with_dedup(
            db,
            battery.id,
            "SENSOR_FAULT",
            "warning" if telemetry.sensor_status != "fault" else "critical",
            f"Sensor reported status '{telemetry.sensor_status}' ({src}).",
            src,
        )
        if a:
            created.append(a)

    if spec and telemetry.voltage_v is not None:
        if spec.maximum_charge_voltage is not None and telemetry.voltage_v > spec.maximum_charge_voltage:
            a = create_alert_with_dedup(
                db,
                battery.id,
                "OVERVOLTAGE",
                "critical",
                f"Voltage {telemetry.voltage_v:.2f}V exceeded max charge limit {spec.maximum_charge_voltage:.2f}V.",
                src,
            )
            if a:
                created.append(a)
        if spec.minimum_operating_voltage is not None and telemetry.voltage_v < spec.minimum_operating_voltage:
            a = create_alert_with_dedup(
                db,
                battery.id,
                "UNDERVOLTAGE",
                "critical",
                f"Voltage {telemetry.voltage_v:.2f}V dropped below minimum operating voltage {spec.minimum_operating_voltage:.2f}V.",
                src,
            )
            if a:
                created.append(a)

    if spec and telemetry.current_a is not None:
        if spec.maximum_discharge_current is not None and telemetry.current_a > spec.maximum_discharge_current:
            a = create_alert_with_dedup(
                db,
                battery.id,
                "OVERCURRENT_DISCHARGE",
                "critical",
                f"Discharge current {telemetry.current_a:.2f}A exceeded limit {spec.maximum_discharge_current:.2f}A.",
                src,
            )
            if a:
                created.append(a)
        if spec.maximum_charge_current is not None and telemetry.current_a < -spec.maximum_charge_current:
            a = create_alert_with_dedup(
                db,
                battery.id,
                "OVERCURRENT_CHARGE",
                "critical",
                f"Charge current {abs(telemetry.current_a):.2f}A exceeded limit {spec.maximum_charge_current:.2f}A.",
                src,
            )
            if a:
                created.append(a)

    if spec and telemetry.battery_temperature_c is not None:
        if spec.operating_temperature_max is not None and telemetry.battery_temperature_c > spec.operating_temperature_max:
            a = create_alert_with_dedup(
                db,
                battery.id,
                "ELEVATED_TEMPERATURE",
                "critical",
                f"Battery temperature {telemetry.battery_temperature_c:.1f}C exceeded limit {spec.operating_temperature_max:.1f}C.",
                src,
            )
            if a:
                created.append(a)
        elif spec.operating_temperature_min is not None and telemetry.battery_temperature_c < spec.operating_temperature_min:
            a = create_alert_with_dedup(
                db,
                battery.id,
                "LOW_TEMPERATURE",
                "warning",
                f"Battery temperature {telemetry.battery_temperature_c:.1f}C below minimum {spec.operating_temperature_min:.1f}C.",
                src,
            )
            if a:
                created.append(a)

    soc_val = metric.estimated_soc if metric else telemetry.soc_percent
    if soc_val is not None and soc_val <= 15.0:
        a = create_alert_with_dedup(
            db,
            battery.id,
            "LOW_SOC",
            "warning" if soc_val > 8.0 else "critical",
            f"Estimated State of Charge is low ({soc_val:.1f}%).",
            src,
        )
        if a:
            created.append(a)

    return created
