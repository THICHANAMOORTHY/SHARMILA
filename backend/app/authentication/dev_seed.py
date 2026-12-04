from __future__ import annotations

import secrets
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.authentication.security import hash_api_credential, hash_password
from app.core.config import get_settings
from app.core.logging_config import get_logger
from app.integrity.service import get_integrity_service
from app.models.entities import (
    Battery,
    BatterySpecification,
    Device,
    NotificationPreference,
    Profile,
)

logger = get_logger("batterychain.dev_seed")

DEV_ACCOUNTS = [
    ("Admin Operator", "admin@batterychain.org", "BatteryChain Operations", "administrator"),
    ("CellWorks Manufacturer", "manufacturer@batterychain.org", "VoltCore Manufacturing", "manufacturer"),
    ("EV Supply Distributor", "distributor@batterychain.org", "GridLink Logistics", "distributor"),
    ("Demo EV Owner", "owner@batterychain.org", "Private EV Fleet", "ev_owner"),
    ("EV Diagnostics Centre", "service@batterychain.org", "Apex EV Service", "service_centre"),
    ("EcoRecover Recycler", "recycler@batterychain.org", "CircularCell Recycling", "recycler"),
]


def seed_development_environment(db: Session) -> None:
    """
    Seeds development-only demo accounts, prototype battery BAT-2026-0001,
    and SIM-001 / ESP32-001 device registrations.
    Never executes when APP_ENV=production or DEV_AUTH_MODE=false.
    """
    settings = get_settings()
    if settings.APP_ENV == "production" or not settings.DEV_AUTH_MODE:
        return

    existing_profiles = db.query(Profile).count()
    if existing_profiles == 0:
        dev_pass_hash = hash_password("BatteryChainDev!2026")
        for full_name, email, org, role in DEV_ACCOUNTS:
            prof = Profile(
                full_name=full_name,
                email=email,
                organization=org,
                role=role,
                account_status="active",
                password_hash=dev_pass_hash,
            )
            db.add(prof)
            db.flush()
            db.add(NotificationPreference(user_id=prof.id, email_enabled=True, dashboard_enabled=True, minimum_severity="warning"))
        db.commit()
        logger.info("Seeded development demo user profiles (DEV_AUTH_MODE=true).")

    existing_battery = db.query(Battery).filter(Battery.battery_code == "BAT-2026-0001").first()
    if existing_battery is None:
        mfg = db.query(Profile).filter(Profile.role == "manufacturer").first()
        owner = db.query(Profile).filter(Profile.role == "ev_owner").first()
        battery = Battery(
            battery_code="BAT-2026-0001",
            serial_number="SN-2S2200-2026-0001",
            manufacturer_id=mfg.id if mfg else None,
            current_owner_id=owner.id if owner else None,
            rfid_uid="RFID-7A4F-2201",
            qr_public_token="BCPUB-" + secrets.token_hex(8).upper(),
            chemistry="Li-ion 2S (Protected)",
            nominal_voltage=7.4,
            rated_capacity_ah=2.2,
            series_cell_count=2,
            manufacturing_date=date(2026, 10, 15),
            lifecycle_stage="In Operation",
            operational_status="normal",
        )
        db.add(battery)
        db.flush()

        db.add(
            BatterySpecification(
                battery_id=battery.id,
                maximum_charge_voltage=8.4,
                minimum_operating_voltage=6.0,
                maximum_charge_current=2.2,
                maximum_discharge_current=4.4,
                operating_temperature_min=0.0,
                operating_temperature_max=45.0,
                specification_source="Academic prototype 2S 7.4V 2200mAh protected Li-ion pack configuration",
                specification_document="Prototype BMS protection serves as primary electrical cutoff.",
            )
        )

        integrity = get_integrity_service()
        integrity.hash_and_stage_lifecycle_event(
            db=db,
            battery_id=battery.id,
            event_type="BATTERY_REGISTERED",
            previous_stage=None,
            new_stage="In Operation",
            performed_by=mfg.id if mfg else None,
            event_payload={
                "battery_code": battery.battery_code,
                "chemistry": battery.chemistry,
                "nominal_voltage": battery.nominal_voltage,
                "rated_capacity_ah": battery.rated_capacity_ah,
                "note": "Initial prototype seed registration",
            },
            event_timestamp=datetime.now(timezone.utc),
        )

        # Seed ESP32 hardware placeholder device & Simulator device
        if db.query(Device).filter(Device.device_code == "ESP32-001").first() is None:
            db.add(
                Device(
                    device_code="ESP32-001",
                    battery_id=battery.id,
                    firmware_version="1.0.0-esp32",
                    credential_hash=hash_api_credential(settings.DEVICE_API_KEY),
                    device_kind="esp32",
                    sampling_interval_sec=5,
                    connection_status="offline",
                )
            )
        if db.query(Device).filter(Device.device_code == "SIM-001").first() is None:
            db.add(
                Device(
                    device_code="SIM-001",
                    battery_id=battery.id,
                    firmware_version="1.0.0-sim",
                    credential_hash=hash_api_credential(settings.SIMULATOR_API_KEY),
                    device_kind="simulator",
                    sampling_interval_sec=2,
                    connection_status="offline",
                )
            )
        db.commit()
        logger.info("Seeded prototype battery BAT-2026-0001 and devices ESP32-001 / SIM-001.")
