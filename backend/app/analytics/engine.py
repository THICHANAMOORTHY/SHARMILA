from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.entities import Battery, BatteryMetric, MaintenanceRecord, Telemetry

# Maximum gap in seconds before Coulomb counting marks SOC integration uncertain
MAX_SAFE_INTEGRATION_GAP_SEC = 120.0


def compute_instantaneous_power_w(voltage_v: Optional[float], current_a: Optional[float]) -> Optional[float]:
    if voltage_v is None or current_a is None:
        return None
    return round(voltage_v * current_a, 4)


def compute_measured_soh(measured_capacity_ah: Optional[float], rated_capacity_ah: float) -> Optional[float]:
    if measured_capacity_ah is None or rated_capacity_ah <= 0:
        return None
    return round((measured_capacity_ah / rated_capacity_ah) * 100.0, 2)


def update_battery_analytics_for_telemetry(
    db: Session,
    battery: Battery,
    new_point: Telemetry,
    initial_soc_hint: Optional[float] = None,
) -> BatteryMetric:
    """
    Deterministic non-ML physics engine:
    - Positive current = discharge; Negative current = charging
    - Integrates discharge & charge energy (Wh) and throughput (Ah) separately
    - Coulomb counting SOC(t) = SOC(prev) - 100 * (I * dt) / (3600 * effective_capacity)
    - Marks uncertainty if interval > MAX_SAFE_INTEGRATION_GAP_SEC or current/capacity unknown
    """
    source = new_point.data_source

    prev_metric = (
        db.query(BatteryMetric)
        .filter(BatteryMetric.battery_id == battery.id, BatteryMetric.data_source == source)
        .order_by(BatteryMetric.timestamp.desc())
        .first()
    )
    prev_telemetry = (
        db.query(Telemetry)
        .filter(
            Telemetry.battery_id == battery.id,
            Telemetry.data_source == source,
            Telemetry.id != new_point.id,
        )
        .order_by(Telemetry.timestamp.desc())
        .first()
    )

    latest_maint = (
        db.query(MaintenanceRecord)
        .filter(
            MaintenanceRecord.battery_id == battery.id,
            MaintenanceRecord.measured_soh.isnot(None),
        )
        .order_by(MaintenanceRecord.inspection_date.desc())
        .first()
    )

    measured_soh = latest_maint.measured_soh if latest_maint else None
    effective_capacity_ah = (
        latest_maint.measured_capacity_ah
        if (latest_maint and latest_maint.measured_capacity_ah)
        else battery.rated_capacity_ah
    )

    energy_consumed_wh = prev_metric.energy_consumed_wh if prev_metric else 0.0
    energy_charged_wh = prev_metric.energy_charged_wh if prev_metric else 0.0
    charge_ah = prev_metric.charge_throughput_ah if prev_metric else 0.0
    discharge_ah = prev_metric.discharge_throughput_ah if prev_metric else 0.0

    prev_soc = prev_metric.estimated_soc if prev_metric and prev_metric.estimated_soc is not None else initial_soc_hint
    soc_uncertainty = prev_metric.soc_uncertainty_percent if (prev_metric and prev_metric.soc_uncertainty_percent is not None) else (2.0 if prev_soc is not None else 25.0)

    if prev_soc is None:
        # Cannot claim accurate SOC when initial SOC is unknown; estimate coarsely from 2S OCV only with high uncertainty
        if new_point.voltage_v is not None and battery.series_cell_count >= 1:
            per_cell = new_point.voltage_v / battery.series_cell_count
            coarse = max(0.0, min(100.0, (per_cell - 3.0) / (4.2 - 3.0) * 100.0))
            prev_soc = round(coarse, 2)
            soc_uncertainty = 18.0

    new_soc = prev_soc

    if prev_telemetry is not None and new_point.current_a is not None and new_point.voltage_v is not None:
        ts_new = new_point.timestamp.replace(tzinfo=timezone.utc) if new_point.timestamp.tzinfo is None else new_point.timestamp
        ts_prev = prev_telemetry.timestamp.replace(tzinfo=timezone.utc) if prev_telemetry.timestamp.tzinfo is None else prev_telemetry.timestamp
        dt_sec = max(0.0, (ts_new - ts_prev).total_seconds())

        if dt_sec > MAX_SAFE_INTEGRATION_GAP_SEC:
            # Long telemetry gap: do not blindly integrate energy/coulombs across missing interval
            soc_uncertainty = min(50.0, (soc_uncertainty or 5.0) + 10.0)
        elif dt_sec > 0:
            avg_i = (
                (prev_telemetry.current_a + new_point.current_a) / 2.0
                if prev_telemetry.current_a is not None
                else new_point.current_a
            )
            avg_v = (
                (prev_telemetry.voltage_v + new_point.voltage_v) / 2.0
                if prev_telemetry.voltage_v is not None
                else new_point.voltage_v
            )
            delta_ah = abs(avg_i) * dt_sec / 3600.0
            delta_wh = abs(avg_v * avg_i) * dt_sec / 3600.0

            if avg_i >= 0:
                discharge_ah += delta_ah
                energy_consumed_wh += delta_wh
            else:
                charge_ah += delta_ah
                energy_charged_wh += delta_wh

            if prev_soc is not None and effective_capacity_ah > 0:
                delta_soc = 100.0 * (avg_i * dt_sec) / (3600.0 * effective_capacity_ah)
                new_soc = round(max(0.0, min(100.0, prev_soc - delta_soc)), 2)
    else:
        if new_point.current_a is None or new_point.voltage_v is None:
            soc_uncertainty = min(50.0, (soc_uncertainty or 5.0) + 5.0)

    if initial_soc_hint is not None:
        new_soc = round(max(0.0, min(100.0, initial_soc_hint)), 2)
        soc_uncertainty = 2.0

    # Equivalent Full Cycles convention: cumulative discharge Ah / rated capacity Ah
    efc = round(discharge_ah / battery.rated_capacity_ah, 4) if battery.rated_capacity_ah > 0 else 0.0

    new_point.soc_percent = new_soc

    metric = BatteryMetric(
        battery_id=battery.id,
        timestamp=new_point.timestamp,
        energy_consumed_wh=round(energy_consumed_wh, 5),
        energy_charged_wh=round(energy_charged_wh, 5),
        charge_throughput_ah=round(charge_ah, 5),
        discharge_throughput_ah=round(discharge_ah, 5),
        equivalent_full_cycles=efc,
        estimated_soc=new_soc,
        soc_uncertainty_percent=round(soc_uncertainty, 2) if soc_uncertainty is not None else None,
        measured_soh=measured_soh,
        predicted_soh=prev_metric.predicted_soh if prev_metric else None,
        predicted_rul_cycles=prev_metric.predicted_rul_cycles if prev_metric else None,
        degradation_rate=prev_metric.degradation_rate if prev_metric else None,
        data_source=source,
    )
    db.add(metric)
    return metric


def summarize_telemetry_window(points: List[Telemetry], battery: Battery) -> Dict[str, Any]:
    if not points:
        return {
            "sample_count": 0,
            "average_voltage_v": None,
            "minimum_voltage_v": None,
            "maximum_voltage_v": None,
            "average_current_a": None,
            "peak_current_a": None,
            "maximum_temperature_c": None,
            "minimum_temperature_c": None,
            "temperature_variation_c": None,
            "voltage_sag_v": None,
            "operating_duration_sec": 0.0,
            "motor_running_duration_sec": 0.0,
        }

    ordered = sorted(points, key=lambda p: p.timestamp)
    voltages = [p.voltage_v for p in ordered if p.voltage_v is not None]
    currents = [p.current_a for p in ordered if p.current_a is not None]
    temps = [p.battery_temperature_c for p in ordered if p.battery_temperature_c is not None]

    idle_voltages = [p.voltage_v for p in ordered if p.voltage_v is not None and p.motor_status in ("idle", "off")]
    load_voltages = [p.voltage_v for p in ordered if p.voltage_v is not None and p.motor_status in ("running", "starting", "stalled")]
    voltage_sag = None
    if idle_voltages and load_voltages:
        voltage_sag = round(max(0.0, (sum(idle_voltages) / len(idle_voltages)) - min(load_voltages)), 4)

    motor_running_sec = 0.0
    for idx in range(1, len(ordered)):
        dt = max(0.0, (ordered[idx].timestamp - ordered[idx - 1].timestamp).total_seconds())
        if dt <= MAX_SAFE_INTEGRATION_GAP_SEC and ordered[idx].motor_status in ("running", "starting"):
            motor_running_sec += dt

    operating_duration_sec = max(0.0, (ordered[-1].timestamp - ordered[0].timestamp).total_seconds())

    return {
        "sample_count": len(ordered),
        "average_voltage_v": round(sum(voltages) / len(voltages), 4) if voltages else None,
        "minimum_voltage_v": round(min(voltages), 4) if voltages else None,
        "maximum_voltage_v": round(max(voltages), 4) if voltages else None,
        "average_current_a": round(sum(currents) / len(currents), 4) if currents else None,
        "peak_current_a": round(max(currents, key=abs), 4) if currents else None,
        "maximum_temperature_c": round(max(temps), 2) if temps else None,
        "minimum_temperature_c": round(min(temps), 2) if temps else None,
        "temperature_variation_c": round(max(temps) - min(temps), 2) if len(temps) >= 2 else (0.0 if temps else None),
        "voltage_sag_v": voltage_sag,
        "operating_duration_sec": round(operating_duration_sec, 1),
        "motor_running_duration_sec": round(motor_running_sec, 1),
        "cycle_counting_convention": "Cumulative discharge Ah / rated capacity Ah",
        "rated_capacity_ah": battery.rated_capacity_ah,
    }
