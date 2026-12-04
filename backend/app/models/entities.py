from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


JSONVariant = JSON().with_variant(JSONB(), "postgresql")


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    auth_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, unique=True, nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    organization: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    role: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    account_status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    password_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class Battery(Base):
    __tablename__ = "batteries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    serial_number: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    manufacturer_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=True)
    current_owner_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=True, index=True)
    rfid_uid: Mapped[Optional[str]] = mapped_column(String(64), unique=True, nullable=True)
    qr_public_token: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    chemistry: Mapped[str] = mapped_column(String(64), nullable=False)
    nominal_voltage: Mapped[float] = mapped_column(Float, nullable=False)
    rated_capacity_ah: Mapped[float] = mapped_column(Float, nullable=False)
    series_cell_count: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    manufacturing_date: Mapped[date] = mapped_column(Date, nullable=False)
    lifecycle_stage: Mapped[str] = mapped_column(String(64), nullable=False, default="Manufactured", index=True)
    operational_status: Mapped[str] = mapped_column(String(32), nullable=False, default="normal")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    specifications: Mapped[Optional["BatterySpecification"]] = relationship(
        back_populates="battery", uselist=False, cascade="all, delete-orphan"
    )


class BatterySpecification(Base):
    __tablename__ = "battery_specifications"

    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), primary_key=True)
    maximum_charge_voltage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    minimum_operating_voltage: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    maximum_charge_current: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    maximum_discharge_current: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    operating_temperature_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    operating_temperature_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    specification_source: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    specification_document: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    battery: Mapped["Battery"] = relationship(back_populates="specifications")


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    device_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    battery_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="SET NULL"), nullable=True, index=True)
    firmware_version: Mapped[str] = mapped_column(String(64), nullable=False, default="1.0.0")
    credential_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    device_kind: Mapped[str] = mapped_column(String(24), nullable=False, default="esp32")
    sampling_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=5)
    connection_status: Mapped[str] = mapped_column(String(24), nullable=False, default="offline")
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class SimulationSession(Base):
    __tablename__ = "simulation_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    scenario_name: Mapped[str] = mapped_column(String(128), nullable=False)
    configuration: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    started_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    session_status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")


class Telemetry(Base):
    __tablename__ = "telemetry"
    __table_args__ = (
        UniqueConstraint("device_id", "message_id", name="uq_telemetry_device_msg"),
        Index("idx_telemetry_battery_ts_orm", "battery_id", "timestamp"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False)
    device_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)
    message_id: Mapped[str] = mapped_column(String(128), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    voltage_v: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_a: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    battery_temperature_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ambient_temperature_c: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    humidity_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    power_w: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    soc_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    motor_status: Mapped[str] = mapped_column(String(24), nullable=False, default="idle")
    data_source: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    sensor_status: Mapped[str] = mapped_column(String(24), nullable=False, default="healthy")
    simulation_session_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        Uuid, ForeignKey("simulation_sessions.id", ondelete="SET NULL"), nullable=True
    )


class BatteryMetric(Base):
    __tablename__ = "battery_metrics"
    __table_args__ = (Index("idx_battery_metrics_battery_ts_orm", "battery_id", "timestamp"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    energy_consumed_wh: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    energy_charged_wh: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    charge_throughput_ah: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    discharge_throughput_ah: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    equivalent_full_cycles: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    estimated_soc: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    soc_uncertainty_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    measured_soh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_soh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_rul_cycles: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    degradation_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    data_source: Mapped[str] = mapped_column(String(24), nullable=False)


class LifecycleEvent(Base):
    __tablename__ = "lifecycle_events"
    __table_args__ = (Index("idx_lifecycle_battery_ts_orm", "battery_id", "event_timestamp"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_stage: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    new_stage: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    performed_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    event_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    event_payload: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    record_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    integrity_status: Mapped[str] = mapped_column(String(32), nullable=False, default="hashed_offchain")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class OwnershipTransfer(Base):
    __tablename__ = "ownership_transfers"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False)
    proposed_owner_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False)
    initiated_by: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="RESTRICT"), nullable=False)
    transfer_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    initiated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False, index=True)
    service_centre_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    inspection_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    issue_description: Mapped[str] = mapped_column(Text, nullable=False)
    measured_capacity_ah: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    measured_soh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    action_taken: Mapped[str] = mapped_column(Text, nullable=False)
    recommendation: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_service_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    attachment_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    record_hash: Mapped[str] = mapped_column(String(128), nullable=False)


class MLModel(Base):
    __tablename__ = "ml_models"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    model_type: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_name: Mapped[str] = mapped_column(String(128), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    feature_schema: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    evaluation_metrics: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    artifact_checksum: Mapped[str] = mapped_column(String(128), nullable=False)
    training_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deployment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")


class MLPrediction(Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (Index("idx_ml_predictions_battery_ts_orm", "battery_id", "prediction_timestamp"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False)
    model_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("ml_models.id", ondelete="SET NULL"), nullable=True)
    prediction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    prediction_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    anomaly_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    confidence_or_uncertainty: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    input_features: Mapped[dict[str, Any]] = mapped_column(JSONVariant, nullable=False, default=dict)
    prediction_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    data_source: Mapped[str] = mapped_column(String(24), nullable=False)
    applicability_status: Mapped[str] = mapped_column(String(40), nullable=False, default="experimental_2s_pack")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (Index("idx_alerts_battery_status_orm", "battery_id", "alert_status", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False)
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    alert_status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class SecondLifeAssessment(Base):
    __tablename__ = "second_life_assessments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False, index=True)
    assessor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    measured_soh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_soh: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    inspection_result: Mapped[str] = mapped_column(String(128), nullable=False)
    risk_factors: Mapped[list[str]] = mapped_column(JSONVariant, nullable=False, default=list)
    recommended_application: Mapped[str] = mapped_column(String(128), nullable=False)
    assessment_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending_review")
    assessment_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attachment_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class RecyclingRecord(Base):
    __tablename__ = "recycling_records"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=False, index=True)
    recycler_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    recycling_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    processing_status: Mapped[str] = mapped_column(String(32), nullable=False)
    certificate_path: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    record_hash: Mapped[str] = mapped_column(String(128), nullable=False)


class NotificationPreference(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    dashboard_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    minimum_severity: Mapped[str] = mapped_column(String(24), nullable=False, default="warning")


class NotificationDelivery(Base):
    __tablename__ = "notification_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    alert_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("alerts.id", ondelete="CASCADE"), nullable=False)
    recipient_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    delivery_channel: Mapped[str] = mapped_column(String(24), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    battery_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("batteries.id", ondelete="CASCADE"), nullable=True)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False, default="pdf")
    generated_by: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    report_status: Mapped[str] = mapped_column(String(24), nullable=False, default="completed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    actor_id: Mapped[Optional[uuid.UUID]] = mapped_column(Uuid, ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSONVariant, nullable=False, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)


class IntegrityOutbox(Base):
    __tablename__ = "integrity_outbox"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    lifecycle_event_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("lifecycle_events.id", ondelete="CASCADE"), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default="1.0")
    canonical_record_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    processing_status: Mapped[str] = mapped_column(String(24), nullable=False, default="not_enabled")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tx_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    chain_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    contract_address: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    block_number: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    processed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
