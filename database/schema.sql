-- ==============================================================================
-- BatteryChain AI — Authoritative Supabase / PostgreSQL Schema
-- All timestamps stored in UTC (TIMESTAMPTZ).
-- ==============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- 1. User Profiles (linked to Supabase auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    auth_user_id UUID UNIQUE,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    organization TEXT,
    role TEXT NOT NULL CHECK (role IN (
        'administrator',
        'manufacturer',
        'distributor',
        'ev_owner',
        'service_centre',
        'recycler'
    )),
    account_status TEXT NOT NULL DEFAULT 'active' CHECK (account_status IN ('active', 'inactive', 'pending')),
    password_hash TEXT, -- Used ONLY in explicit local_dev mode; NULL when using Supabase Auth
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_profiles_auth_user_id ON public.profiles(auth_user_id);
CREATE INDEX IF NOT EXISTS idx_profiles_role ON public.profiles(role);

-- 2. Batteries
CREATE TABLE IF NOT EXISTS public.batteries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_code TEXT NOT NULL UNIQUE,
    serial_number TEXT NOT NULL UNIQUE,
    manufacturer_id UUID REFERENCES public.profiles(id) ON DELETE RESTRICT,
    current_owner_id UUID REFERENCES public.profiles(id) ON DELETE RESTRICT,
    rfid_uid TEXT UNIQUE,
    qr_public_token TEXT NOT NULL UNIQUE,
    chemistry TEXT NOT NULL,
    nominal_voltage NUMERIC(6, 3) NOT NULL CHECK (nominal_voltage > 0),
    rated_capacity_ah NUMERIC(8, 3) NOT NULL CHECK (rated_capacity_ah > 0),
    series_cell_count INTEGER NOT NULL DEFAULT 2 CHECK (series_cell_count >= 1),
    manufacturing_date DATE NOT NULL,
    lifecycle_stage TEXT NOT NULL DEFAULT 'Manufactured' CHECK (lifecycle_stage IN (
        'Manufactured',
        'In Distribution',
        'Assigned to EV Owner',
        'In Operation',
        'Under Maintenance',
        'Returned to Operation',
        'Second-Life Assessment',
        'Second-Life Operation',
        'Retired',
        'Recycled'
    )),
    operational_status TEXT NOT NULL DEFAULT 'normal' CHECK (operational_status IN (
        'normal', 'warning', 'critical', 'maintenance', 'offline', 'retired', 'recycled'
    )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_batteries_owner ON public.batteries(current_owner_id);
CREATE INDEX IF NOT EXISTS idx_batteries_stage ON public.batteries(lifecycle_stage);
CREATE INDEX IF NOT EXISTS idx_batteries_qr_token ON public.batteries(qr_public_token);

-- 3. Battery Specifications (nullable limits when manufacturer doc unavailable)
CREATE TABLE IF NOT EXISTS public.battery_specifications (
    battery_id UUID PRIMARY KEY REFERENCES public.batteries(id) ON DELETE CASCADE,
    maximum_charge_voltage NUMERIC(6, 3),
    minimum_operating_voltage NUMERIC(6, 3),
    maximum_charge_current NUMERIC(7, 3),
    maximum_discharge_current NUMERIC(7, 3),
    operating_temperature_min NUMERIC(5, 2),
    operating_temperature_max NUMERIC(5, 2),
    specification_source TEXT,
    specification_document TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 4. IoT Devices
CREATE TABLE IF NOT EXISTS public.devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_code TEXT NOT NULL UNIQUE,
    battery_id UUID REFERENCES public.batteries(id) ON DELETE SET NULL,
    firmware_version TEXT NOT NULL DEFAULT '1.0.0',
    credential_hash TEXT NOT NULL,
    device_kind TEXT NOT NULL DEFAULT 'esp32' CHECK (device_kind IN ('esp32', 'simulator')),
    sampling_interval_sec INTEGER NOT NULL DEFAULT 5 CHECK (sampling_interval_sec >= 1),
    connection_status TEXT NOT NULL DEFAULT 'offline' CHECK (connection_status IN ('online', 'offline', 'degraded')),
    last_seen TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_devices_battery ON public.devices(battery_id);

-- 5. Simulation Sessions
CREATE TABLE IF NOT EXISTS public.simulation_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scenario_name TEXT NOT NULL,
    configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
    started_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    start_time TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    end_time TIMESTAMPTZ,
    session_status TEXT NOT NULL DEFAULT 'running' CHECK (session_status IN ('running', 'paused', 'stopped', 'completed'))
);

-- 6. Telemetry
CREATE TABLE IF NOT EXISTS public.telemetry (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    device_id UUID REFERENCES public.devices(id) ON DELETE SET NULL,
    message_id TEXT NOT NULL,
    timestamp TIMESTAMPTZ NOT NULL,
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    voltage_v NUMERIC(8, 4),
    current_a NUMERIC(8, 4),
    battery_temperature_c NUMERIC(6, 2),
    ambient_temperature_c NUMERIC(6, 2),
    humidity_percent NUMERIC(5, 2),
    power_w NUMERIC(10, 4),
    soc_percent NUMERIC(6, 2),
    motor_status TEXT NOT NULL DEFAULT 'idle' CHECK (motor_status IN ('idle', 'starting', 'running', 'stalled', 'off', 'unknown')),
    data_source TEXT NOT NULL CHECK (data_source IN ('hardware', 'simulator', 'replay')),
    sensor_status TEXT NOT NULL DEFAULT 'healthy' CHECK (sensor_status IN ('healthy', 'degraded', 'fault', 'partial')),
    simulation_session_id UUID REFERENCES public.simulation_sessions(id) ON DELETE SET NULL,
    UNIQUE (device_id, message_id)
);

CREATE INDEX IF NOT EXISTS idx_telemetry_battery_ts ON public.telemetry(battery_id, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_telemetry_source ON public.telemetry(data_source);

-- 7. Battery Metrics (Calculated Analytics)
CREATE TABLE IF NOT EXISTS public.battery_metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL,
    energy_consumed_wh NUMERIC(12, 5) NOT NULL DEFAULT 0,
    energy_charged_wh NUMERIC(12, 5) NOT NULL DEFAULT 0,
    charge_throughput_ah NUMERIC(12, 5) NOT NULL DEFAULT 0,
    discharge_throughput_ah NUMERIC(12, 5) NOT NULL DEFAULT 0,
    equivalent_full_cycles NUMERIC(10, 4) NOT NULL DEFAULT 0,
    estimated_soc NUMERIC(6, 2),
    soc_uncertainty_percent NUMERIC(5, 2),
    measured_soh NUMERIC(6, 2),
    predicted_soh NUMERIC(6, 2),
    predicted_rul_cycles NUMERIC(10, 2),
    degradation_rate NUMERIC(10, 6),
    data_source TEXT NOT NULL CHECK (data_source IN ('hardware', 'simulator', 'replay'))
);

CREATE INDEX IF NOT EXISTS idx_battery_metrics_battery_ts ON public.battery_metrics(battery_id, timestamp DESC);

-- 8. Lifecycle Events (Append-only intent)
CREATE TABLE IF NOT EXISTS public.lifecycle_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    previous_stage TEXT,
    new_stage TEXT,
    performed_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    event_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    event_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    record_hash TEXT NOT NULL,
    integrity_status TEXT NOT NULL DEFAULT 'hashed_offchain' CHECK (integrity_status IN (
        'hashed_offchain', 'not_enabled', 'pending', 'submitted', 'confirmed', 'failed'
    )),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_lifecycle_events_battery_ts ON public.lifecycle_events(battery_id, event_timestamp DESC);

-- 9. Ownership Transfers
CREATE TABLE IF NOT EXISTS public.ownership_transfers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    previous_owner_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    proposed_owner_id UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    initiated_by UUID NOT NULL REFERENCES public.profiles(id) ON DELETE RESTRICT,
    transfer_status TEXT NOT NULL DEFAULT 'pending' CHECK (transfer_status IN ('pending', 'accepted', 'rejected', 'cancelled')),
    initiated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    accepted_at TIMESTAMPTZ,
    rejected_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_ownership_transfers_battery ON public.ownership_transfers(battery_id, initiated_at DESC);

-- 10. Maintenance Records
CREATE TABLE IF NOT EXISTS public.maintenance_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    service_centre_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    inspection_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    issue_description TEXT NOT NULL,
    measured_capacity_ah NUMERIC(8, 3),
    measured_soh NUMERIC(6, 2),
    action_taken TEXT NOT NULL,
    recommendation TEXT,
    next_service_date DATE,
    attachment_path TEXT,
    record_hash TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_maintenance_battery_date ON public.maintenance_records(battery_id, inspection_date DESC);

-- 11. ML Models Registry
CREATE TABLE IF NOT EXISTS public.ml_models (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    model_name TEXT NOT NULL,
    model_type TEXT NOT NULL CHECK (model_type IN ('anomaly', 'soh', 'rul', 'degradation')),
    model_version TEXT NOT NULL,
    dataset_name TEXT NOT NULL,
    dataset_version TEXT NOT NULL,
    feature_schema JSONB NOT NULL DEFAULT '{}'::jsonb,
    evaluation_metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    artifact_checksum TEXT NOT NULL,
    training_timestamp TIMESTAMPTZ NOT NULL,
    deployment_status TEXT NOT NULL DEFAULT 'active' CHECK (deployment_status IN ('active', 'archived', 'unavailable'))
);

-- 12. ML Predictions
CREATE TABLE IF NOT EXISTS public.ml_predictions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    model_id UUID REFERENCES public.ml_models(id) ON DELETE SET NULL,
    prediction_type TEXT NOT NULL CHECK (prediction_type IN ('anomaly', 'soh', 'rul', 'degradation', 'maintenance')),
    prediction_value NUMERIC(12, 4),
    anomaly_score NUMERIC(10, 6),
    confidence_or_uncertainty TEXT,
    input_features JSONB NOT NULL DEFAULT '{}'::jsonb,
    prediction_timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    data_source TEXT NOT NULL CHECK (data_source IN ('hardware', 'simulator', 'replay')),
    applicability_status TEXT NOT NULL DEFAULT 'experimental_2s_pack' CHECK (applicability_status IN (
        'applicable', 'experimental_2s_pack', 'out_of_distribution', 'unavailable'
    ))
);

CREATE INDEX IF NOT EXISTS idx_ml_predictions_battery_ts ON public.ml_predictions(battery_id, prediction_timestamp DESC);

-- 13. Alerts
CREATE TABLE IF NOT EXISTS public.alerts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    alert_type TEXT NOT NULL,
    severity TEXT NOT NULL CHECK (severity IN ('info', 'warning', 'critical')),
    message TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('hardware', 'simulator', 'replay', 'ml', 'system')),
    alert_status TEXT NOT NULL DEFAULT 'open' CHECK (alert_status IN ('open', 'acknowledged', 'resolved')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    acknowledged_at TIMESTAMPTZ,
    resolved_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_alerts_battery_status ON public.alerts(battery_id, alert_status, created_at DESC);

-- 14. Second-Life Assessments
CREATE TABLE IF NOT EXISTS public.second_life_assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    assessor_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    measured_soh NUMERIC(6, 2),
    predicted_soh NUMERIC(6, 2),
    inspection_result TEXT NOT NULL,
    risk_factors JSONB NOT NULL DEFAULT '[]'::jsonb,
    recommended_application TEXT NOT NULL,
    assessment_status TEXT NOT NULL DEFAULT 'pending_review' CHECK (assessment_status IN (
        'pending_review', 'approved_advisory', 'rejected_for_reuse', 'recycling_required'
    )),
    assessment_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    notes TEXT,
    attachment_path TEXT
);

-- 15. Recycling Records
CREATE TABLE IF NOT EXISTS public.recycling_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID NOT NULL REFERENCES public.batteries(id) ON DELETE CASCADE,
    recycler_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    recycling_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processing_status TEXT NOT NULL CHECK (processing_status IN ('received', 'dismantled', 'material_recovered', 'completed')),
    certificate_path TEXT,
    notes TEXT,
    record_hash TEXT NOT NULL
);

-- 16. Notification Preferences & Deliveries
CREATE TABLE IF NOT EXISTS public.notification_preferences (
    user_id UUID PRIMARY KEY REFERENCES public.profiles(id) ON DELETE CASCADE,
    email_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    dashboard_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    minimum_severity TEXT NOT NULL DEFAULT 'warning' CHECK (minimum_severity IN ('info', 'warning', 'critical'))
);

CREATE TABLE IF NOT EXISTS public.notification_deliveries (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    alert_id UUID NOT NULL REFERENCES public.alerts(id) ON DELETE CASCADE,
    recipient_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    delivery_channel TEXT NOT NULL CHECK (delivery_channel IN ('email', 'dashboard')),
    delivery_status TEXT NOT NULL DEFAULT 'pending' CHECK (delivery_status IN ('pending', 'sent', 'failed', 'suppressed')),
    retry_count INTEGER NOT NULL DEFAULT 0,
    delivered_at TIMESTAMPTZ
);

-- 17. Reports
CREATE TABLE IF NOT EXISTS public.reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    battery_id UUID REFERENCES public.batteries(id) ON DELETE CASCADE,
    report_type TEXT NOT NULL,
    file_format TEXT NOT NULL DEFAULT 'pdf' CHECK (file_format IN ('pdf', 'csv')),
    generated_by UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    file_path TEXT NOT NULL,
    report_status TEXT NOT NULL DEFAULT 'completed' CHECK (report_status IN ('pending', 'completed', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 18. Audit Logs (Append-only intent)
CREATE TABLE IF NOT EXISTS public.audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id UUID REFERENCES public.profiles(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_audit_logs_ts ON public.audit_logs(timestamp DESC);

-- 19. Integrity Outbox (Reserved for Future Blockchain Anchoring)
CREATE TABLE IF NOT EXISTS public.integrity_outbox (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    lifecycle_event_id UUID NOT NULL REFERENCES public.lifecycle_events(id) ON DELETE CASCADE,
    schema_version TEXT NOT NULL DEFAULT '1.0',
    canonical_record_hash TEXT NOT NULL,
    processing_status TEXT NOT NULL DEFAULT 'not_enabled' CHECK (processing_status IN (
        'not_enabled', 'pending', 'submitted', 'confirmed', 'failed'
    )),
    retry_count INTEGER NOT NULL DEFAULT 0,
    -- Reserved future blockchain fields (NULL until Phase 11)
    tx_hash TEXT,
    chain_id INTEGER,
    contract_address TEXT,
    block_number BIGINT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ
);
