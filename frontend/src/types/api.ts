export type UserRole =
  | "administrator"
  | "manufacturer"
  | "distributor"
  | "ev_owner"
  | "service_centre"
  | "recycler";

export interface UserProfile {
  id: string;
  full_name: string;
  email: string;
  organization: string | null;
  role: UserRole;
  account_status: string;
  created_at: string;
  updated_at: string;
}

export interface BatterySpec {
  battery_id: string;
  maximum_charge_voltage: number | null;
  minimum_operating_voltage: number | null;
  maximum_charge_current: number | null;
  maximum_discharge_current: number | null;
  operating_temperature_min: number | null;
  operating_temperature_max: number | null;
  specification_source: string | null;
  specification_document: string | null;
  updated_at: string;
}

export interface Battery {
  id: string;
  battery_code: string;
  serial_number: string;
  manufacturer_id: string | null;
  current_owner_id: string | null;
  rfid_uid: string | null;
  qr_public_token: string;
  chemistry: string;
  nominal_voltage: number;
  rated_capacity_ah: number;
  series_cell_count: number;
  manufacturing_date: string;
  lifecycle_stage: string;
  operational_status: string;
  created_at: string;
  updated_at: string;
  specifications: BatterySpec | null;
}

export interface TelemetryPoint {
  id: string;
  battery_id: string;
  device_id: string | null;
  message_id: string;
  timestamp: string;
  received_at: string;
  voltage_v: number | null;
  current_a: number | null;
  battery_temperature_c: number | null;
  ambient_temperature_c: number | null;
  humidity_percent: number | null;
  power_w: number | null;
  soc_percent: number | null;
  motor_status: string;
  data_source: "hardware" | "simulator" | "replay";
  sensor_status: string;
  simulation_session_id: string | null;
}

export interface BatteryMetric {
  id: string;
  battery_id: string;
  timestamp: string;
  energy_consumed_wh: number;
  energy_charged_wh: number;
  charge_throughput_ah: number;
  discharge_throughput_ah: number;
  equivalent_full_cycles: number;
  estimated_soc: number | null;
  soc_uncertainty_percent: number | null;
  measured_soh: number | null;
  predicted_soh: number | null;
  predicted_rul_cycles: number | null;
  degradation_rate: number | null;
  data_source: string;
}

export interface AlertItem {
  id: string;
  battery_id: string;
  alert_type: string;
  severity: "info" | "warning" | "critical";
  message: string;
  source: string;
  alert_status: "open" | "acknowledged" | "resolved";
  created_at: string;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  resolved_at: string | null;
}

export interface LifecycleEvent {
  id: string;
  battery_id: string;
  event_type: string;
  previous_stage: string | null;
  new_stage: string | null;
  performed_by: string | null;
  event_timestamp: string;
  event_payload: Record<string, unknown>;
  record_hash: string;
  integrity_status: string;
  created_at: string;
}

export interface OwnershipTransfer {
  id: string;
  battery_id: string;
  previous_owner_id: string;
  proposed_owner_id: string;
  initiated_by: string;
  transfer_status: string;
  initiated_at: string;
  accepted_at: string | null;
  rejected_at: string | null;
}

export interface MaintenanceRecord {
  id: string;
  battery_id: string;
  service_centre_id: string | null;
  inspection_date: string;
  issue_description: string;
  measured_capacity_ah: number | null;
  measured_soh: number | null;
  action_taken: string;
  recommendation: string | null;
  next_service_date: string | null;
  attachment_path: string | null;
  record_hash: string;
}

export interface DeviceItem {
  id: string;
  device_code: string;
  battery_id: string | null;
  firmware_version: string;
  device_kind: string;
  sampling_interval_sec: number;
  connection_status: string;
  last_seen: string | null;
  created_at: string;
}

export interface ReportItem {
  id: string;
  battery_id: string | null;
  report_type: string;
  file_format: string;
  report_status: string;
  created_at: string;
  download_url: string;
}

export interface SystemStatus {
  application: string;
  version: string;
  environment: string;
  database_connected: boolean;
  database_backend: string;
  supabase_configured: boolean;
  auth_provider: string;
  blockchain_enabled: boolean;
  blockchain_notice: string;
  email_provider: string;
  active_ws_subscribers: number;
  ml_models: Array<Record<string, unknown>>;
  timestamp_utc: string;
}
