from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


RoleLiteral = Literal[
    "administrator",
    "manufacturer",
    "distributor",
    "ev_owner",
    "service_centre",
    "recycler",
]

LifecycleStageLiteral = Literal[
    "Manufactured",
    "In Distribution",
    "Assigned to EV Owner",
    "In Operation",
    "Under Maintenance",
    "Returned to Operation",
    "Second-Life Assessment",
    "Second-Life Operation",
    "Retired",
    "Recycled",
]


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth & Users ---
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    organization: Optional[str] = Field(default=None, max_length=160)
    # Public self-registration is strictly restricted; privileged roles cannot be self-assigned.


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=6)
    new_password: str = Field(min_length=8, max_length=128)


class ProfileOut(ORMBase):
    id: uuid.UUID
    full_name: str
    email: str
    organization: Optional[str]
    role: str
    account_status: str
    created_at: datetime
    updated_at: datetime


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=160)
    organization: Optional[str] = Field(default=None, max_length=160)


class AdminUserUpdateRequest(BaseModel):
    role: Optional[RoleLiteral] = None
    account_status: Optional[Literal["active", "inactive", "pending"]] = None
    organization: Optional[str] = Field(default=None, max_length=160)


class AdminCreateUserRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    organization: Optional[str] = Field(default=None, max_length=160)
    role: RoleLiteral = "ev_owner"


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    auth_provider: str
    user: ProfileOut


# --- Battery & Specs ---
class BatterySpecIn(BaseModel):
    maximum_charge_voltage: Optional[float] = Field(default=None, gt=0, le=1000)
    minimum_operating_voltage: Optional[float] = Field(default=None, gt=0, le=1000)
    maximum_charge_current: Optional[float] = Field(default=None, gt=0, le=1000)
    maximum_discharge_current: Optional[float] = Field(default=None, gt=0, le=1000)
    operating_temperature_min: Optional[float] = Field(default=None, ge=-50, le=100)
    operating_temperature_max: Optional[float] = Field(default=None, ge=-40, le=120)
    specification_source: Optional[str] = Field(default=None, max_length=255)
    specification_document: Optional[str] = None


class BatterySpecOut(ORMBase, BatterySpecIn):
    battery_id: uuid.UUID
    updated_at: datetime


class BatteryCreateRequest(BaseModel):
    battery_code: str = Field(min_length=3, max_length=64, examples=["BAT-2026-0001"])
    serial_number: str = Field(min_length=3, max_length=128)
    rfid_uid: Optional[str] = Field(default=None, max_length=64)
    chemistry: str = Field(min_length=2, max_length=64, examples=["Li-ion NMC/LCO 2S"])
    nominal_voltage: float = Field(gt=0, le=1000, examples=[7.4])
    rated_capacity_ah: float = Field(gt=0, le=10000, examples=[2.2])
    series_cell_count: int = Field(default=2, ge=1, le=200)
    manufacturing_date: date
    lifecycle_stage: LifecycleStageLiteral = "Manufactured"
    specifications: Optional[BatterySpecIn] = None


class BatteryUpdateRequest(BaseModel):
    rfid_uid: Optional[str] = Field(default=None, max_length=64)
    operational_status: Optional[
        Literal["normal", "warning", "critical", "maintenance", "offline", "retired", "recycled"]
    ] = None
    specifications: Optional[BatterySpecIn] = None


class BatteryOut(ORMBase):
    id: uuid.UUID
    battery_code: str
    serial_number: str
    manufacturer_id: Optional[uuid.UUID]
    current_owner_id: Optional[uuid.UUID]
    rfid_uid: Optional[str]
    qr_public_token: str
    chemistry: str
    nominal_voltage: float
    rated_capacity_ah: float
    series_cell_count: int
    manufacturing_date: date
    lifecycle_stage: str
    operational_status: str
    created_at: datetime
    updated_at: datetime
    specifications: Optional[BatterySpecOut] = None


# --- Devices & IoT Telemetry ---
class DeviceRegisterRequest(BaseModel):
    device_code: str = Field(min_length=3, max_length=64, examples=["ESP32-001"])
    battery_id: Optional[uuid.UUID] = None
    firmware_version: str = Field(default="1.0.0", max_length=64)
    device_kind: Literal["esp32", "simulator"] = "esp32"
    sampling_interval_sec: int = Field(default=5, ge=1, le=3600)


class DeviceOut(ORMBase):
    id: uuid.UUID
    device_code: str
    battery_id: Optional[uuid.UUID]
    firmware_version: str
    device_kind: str
    sampling_interval_sec: int
    connection_status: str
    last_seen: Optional[datetime]
    created_at: datetime


class DeviceRegisterResponse(BaseModel):
    device: DeviceOut
    device_api_key: str
    note: str = "Store this key securely on the device. It will not be displayed again."


class TelemetryIn(BaseModel):
    device_id: str = Field(min_length=2, max_length=64)
    battery_id: str = Field(min_length=2, max_length=64)  # accepts battery_code or UUID
    message_id: str = Field(min_length=3, max_length=128)
    timestamp: datetime
    voltage_v: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    current_a: Optional[float] = Field(default=None, ge=-500.0, le=500.0)
    battery_temperature_c: Optional[float] = Field(default=None, ge=-50.0, le=150.0)
    ambient_temperature_c: Optional[float] = Field(default=None, ge=-50.0, le=100.0)
    humidity_percent: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    motor_status: Literal["idle", "starting", "running", "stalled", "off", "unknown"] = "idle"
    sensor_status: Literal["healthy", "degraded", "fault", "partial"] = "healthy"
    simulation_session_id: Optional[uuid.UUID] = None
    initial_soc_hint: Optional[float] = Field(default=None, ge=0.0, le=100.0)

    @field_validator("timestamp")
    @classmethod
    def ensure_tz(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Timestamp must include timezone (UTC recommended).")
        return v


class TelemetryOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    device_id: Optional[uuid.UUID]
    message_id: str
    timestamp: datetime
    received_at: datetime
    voltage_v: Optional[float]
    current_a: Optional[float]
    battery_temperature_c: Optional[float]
    ambient_temperature_c: Optional[float]
    humidity_percent: Optional[float]
    power_w: Optional[float]
    soc_percent: Optional[float]
    motor_status: str
    data_source: str
    sensor_status: str
    simulation_session_id: Optional[uuid.UUID]


class HeartbeatIn(BaseModel):
    device_id: str
    battery_id: Optional[str] = None
    firmware_version: Optional[str] = None
    sensor_status: Literal["healthy", "degraded", "fault", "partial"] = "healthy"
    timestamp: Optional[datetime] = None


class RfidScanIn(BaseModel):
    rfid_uid: str = Field(min_length=2, max_length=64)
    device_id: Optional[str] = None
    timestamp: Optional[datetime] = None


# --- Lifecycle & Ownership ---
class LifecycleEventCreateRequest(BaseModel):
    new_stage: LifecycleStageLiteral
    notes: Optional[str] = Field(default=None, max_length=1000)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class LifecycleEventOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    event_type: str
    previous_stage: Optional[str]
    new_stage: Optional[str]
    performed_by: Optional[uuid.UUID]
    event_timestamp: datetime
    event_payload: Dict[str, Any]
    record_hash: str
    integrity_status: str
    created_at: datetime


class OwnershipTransferRequest(BaseModel):
    battery_id: uuid.UUID
    proposed_owner_email: EmailStr


class OwnershipTransferOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    previous_owner_id: uuid.UUID
    proposed_owner_id: uuid.UUID
    initiated_by: uuid.UUID
    transfer_status: str
    initiated_at: datetime
    accepted_at: Optional[datetime]
    rejected_at: Optional[datetime]


# --- Maintenance, Second-Life, Recycling ---
class MaintenanceRecordCreateRequest(BaseModel):
    battery_id: uuid.UUID
    issue_description: str = Field(min_length=3, max_length=2000)
    measured_capacity_ah: Optional[float] = Field(default=None, gt=0, le=10000)
    action_taken: str = Field(min_length=3, max_length=2000)
    recommendation: Optional[str] = Field(default=None, max_length=2000)
    next_service_date: Optional[date] = None


class MaintenanceRecordOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    service_centre_id: Optional[uuid.UUID]
    inspection_date: datetime
    issue_description: str
    measured_capacity_ah: Optional[float]
    measured_soh: Optional[float]
    action_taken: str
    recommendation: Optional[str]
    next_service_date: Optional[date]
    attachment_path: Optional[str]
    record_hash: str


class SecondLifeAssessmentCreateRequest(BaseModel):
    battery_id: uuid.UUID
    measured_soh: Optional[float] = Field(default=None, ge=0, le=120)
    inspection_result: str = Field(min_length=3, max_length=200)
    risk_factors: List[str] = Field(default_factory=list)
    recommended_application: Literal[
        "Further testing required",
        "Candidate for low-power stationary application",
        "Candidate for educational demonstration",
        "Not recommended for reuse",
        "Recycling assessment required",
    ]
    assessment_status: Literal[
        "pending_review", "approved_advisory", "rejected_for_reuse", "recycling_required"
    ] = "pending_review"
    notes: Optional[str] = Field(default=None, max_length=2000)


class SecondLifeAssessmentOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    assessor_id: Optional[uuid.UUID]
    measured_soh: Optional[float]
    predicted_soh: Optional[float]
    inspection_result: str
    risk_factors: List[str]
    recommended_application: str
    assessment_status: str
    assessment_date: datetime
    notes: Optional[str]
    attachment_path: Optional[str]


class RecyclingRecordCreateRequest(BaseModel):
    battery_id: uuid.UUID
    processing_status: Literal["received", "dismantled", "material_recovered", "completed"]
    notes: Optional[str] = Field(default=None, max_length=2000)


class RecyclingRecordOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    recycler_id: Optional[uuid.UUID]
    recycling_date: datetime
    processing_status: str
    certificate_path: Optional[str]
    notes: Optional[str]
    record_hash: str


# --- Alerts & Notifications ---
class AlertOut(ORMBase):
    id: uuid.UUID
    battery_id: uuid.UUID
    alert_type: str
    severity: str
    message: str
    source: str
    alert_status: str
    created_at: datetime
    acknowledged_by: Optional[uuid.UUID]
    acknowledged_at: Optional[datetime]
    resolved_at: Optional[datetime]


class NotificationPrefUpdate(BaseModel):
    email_enabled: bool
    dashboard_enabled: bool
    minimum_severity: Literal["info", "warning", "critical"]


# --- Simulator & Reports ---
class SimulatorStartRequest(BaseModel):
    battery_id: Optional[uuid.UUID] = None
    scenario_name: str = Field(default="normal_operation")
    starting_soc: float = Field(default=85.0, ge=0.0, le=100.0)
    battery_capacity_ah: float = Field(default=2.2, gt=0.1, le=500.0)
    sampling_interval_sec: float = Field(default=2.0, ge=0.5, le=60.0)
    load_current_a: float = Field(default=0.8, ge=-10.0, le=20.0)
    ambient_temperature_c: float = Field(default=27.5, ge=-20.0, le=70.0)
    motor_state: Literal["idle", "starting", "running", "stalled", "off"] = "running"
    accelerated_factor: float = Field(default=1.0, ge=1.0, le=60.0)
    random_seed: int = 42


class ReportGenerateRequest(BaseModel):
    battery_id: Optional[uuid.UUID] = None
    report_type: Literal[
        "battery_specification",
        "digital_battery_passport",
        "daily_monitoring",
        "battery_health",
        "energy_consumption",
        "ai_prediction",
        "predictive_maintenance",
        "lifecycle_history",
        "maintenance_inspection",
        "second_life_assessment",
        "recycling",
        "complete_lifecycle",
    ]
    file_format: Literal["pdf", "csv"] = "pdf"
    data_source: Optional[Literal["hardware", "simulator", "replay", "all"]] = "all"
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
