from __future__ import annotations

import asyncio
import math
import random
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.v1.helpers import resolve_battery
from app.authentication.dependencies import get_current_user
from app.core.config import get_settings
from app.core.database import SessionLocal, get_db
from app.core.logging_config import get_logger
from app.models.entities import Battery, Profile, SimulationSession, Telemetry
from app.schemas.common import SimulatorStartRequest
from app.services.websocket_hub import ws_hub

logger = get_logger("batterychain.simulator_api")
router = APIRouter(tags=["Simulator & Historical Replay"])

SCENARIOS: List[Dict[str, str]] = [
    {"id": "normal_operation", "name": "Normal Operation", "description": "Steady 2S Li-ion discharge under light DC motor load."},
    {"id": "battery_charging", "name": "Battery Charging", "description": "8.4V CC/CV charging simulation (negative current)."},
    {"id": "battery_discharging", "name": "Battery Discharging", "description": "Moderate discharge curve with OCV drop."},
    {"id": "dc_motor_startup", "name": "DC Motor Startup", "description": "Initial inrush current spike and transient voltage dip."},
    {"id": "variable_motor_load", "name": "Variable Motor Load", "description": "Dynamic PWM load cycling on simulated DC motor."},
    {"id": "low_soc", "name": "Low SOC", "description": "Approaching 3.0V/cell cutoff (~6.2V pack) with low-SOC alert."},
    {"id": "abnormal_voltage_sag", "name": "Abnormal Voltage Sag", "description": "High internal resistance voltage drop under load."},
    {"id": "high_current", "name": "High Current", "description": "Excessive discharge current exceeding 4.4A pack limit."},
    {"id": "elevated_temperature", "name": "Elevated Temperature", "description": "Thermal ramp above 45C operating limit."},
    {"id": "sensor_failure", "name": "Sensor Failure", "description": "Partial/faulty sensor readings with sensor_status=fault."},
    {"id": "device_disconnection", "name": "Device Disconnection", "description": "Simulates telemetry pause / timeout."},
    {"id": "intermittent_network", "name": "Intermittent Network", "description": "Delayed/burst telemetry delivery."},
    {"id": "accelerated_degradation", "name": "Accelerated Degradation", "description": "Elevated temp + rapid voltage droop across cycles."},
    {"id": "maintenance_required", "name": "Maintenance Required", "description": "Combined capacity fade and thermal drift."},
    {"id": "rfid_scan", "name": "RFID Scan Event", "description": "Simulates tag detection alongside nominal operation."},
    {"id": "second_life_demo", "name": "Second-Life Assessment Demo", "description": "Low-power stationary load on aged pack (~74% SOH)."},
]


class _SimRuntime:
    def __init__(self) -> None:
        self.task: Optional[asyncio.Task] = None
        self.session_id: Optional[uuid.UUID] = None
        self.battery_id: Optional[str] = None
        self.status: str = "stopped"
        self.paused: bool = False
        self.step: int = 0
        self.config: Dict[str, Any] = {}


_sim_state = _SimRuntime()
_replay_state: Dict[str, Any] = {"status": "idle", "points_replayed": 0, "battery_id": None}


def _compute_sim_step(cfg: Dict[str, Any], step: int, rng: random.Random, soc: float) -> tuple[Dict[str, Any], float]:
    scenario = cfg.get("scenario_name", "normal_operation")
    base_i = float(cfg.get("load_current_a", 0.8))
    ambient = float(cfg.get("ambient_temperature_c", 27.5))
    cap = float(cfg.get("battery_capacity_ah", 2.2))
    dt = float(cfg.get("sampling_interval_sec", 2.0)) * float(cfg.get("accelerated_factor", 1.0))

    motor_status = cfg.get("motor_state", "running")
    sensor_status = "healthy"
    current_a = base_i + rng.uniform(-0.05, 0.05)
    temp_offset = 2.5 + 0.05 * min(step, 40)

    if scenario == "battery_charging":
        current_a = -abs(base_i if base_i != 0 else 1.1) + rng.uniform(-0.03, 0.03)
        motor_status = "off"
    elif scenario == "dc_motor_startup":
        current_a = 3.2 if step % 10 < 2 else 0.9
        motor_status = "starting" if step % 10 < 2 else "running"
    elif scenario == "variable_motor_load":
        current_a = max(0.2, 1.2 + 0.9 * math.sin(step * 0.45) + rng.uniform(-0.06, 0.06))
        motor_status = "running"
    elif scenario == "low_soc":
        soc = min(soc, 14.0 - step * 0.25)
    elif scenario == "abnormal_voltage_sag":
        current_a = 2.4
    elif scenario == "high_current":
        current_a = 5.1 + rng.uniform(-0.1, 0.1)
        motor_status = "stalled"
    elif scenario == "elevated_temperature":
        temp_offset = 19.0 + min(step * 0.6, 12.0)
    elif scenario == "sensor_failure":
        sensor_status = "fault"
    elif scenario == "second_life_demo":
        current_a = 0.35
        motor_status = "running"

    new_soc = max(0.0, min(100.0, soc - 100.0 * (current_a * dt) / (3600.0 * cap)))
    # 2S Li-ion open-circuit voltage approximation (6.0V at 0% -> 8.4V at 100%)
    ocv = 6.0 + 2.4 * (new_soc / 100.0)
    internal_r = 0.42 if scenario in ("abnormal_voltage_sag", "accelerated_degradation") else 0.14
    voltage_v = max(5.2, min(8.6, ocv - current_a * internal_r + rng.uniform(-0.015, 0.015)))
    batt_temp = ambient + temp_offset + rng.uniform(-0.2, 0.2)

    payload: Dict[str, Any] = {
        "device_id": "SIM-001",
        "battery_id": cfg["battery_code"],
        "message_id": f"sim-{cfg['session_id']}-{step}",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "voltage_v": None if (scenario == "sensor_failure" and step % 3 == 0) else round(voltage_v, 4),
        "current_a": round(current_a, 4),
        "battery_temperature_c": round(batt_temp, 2),
        "ambient_temperature_c": round(ambient + rng.uniform(-0.2, 0.2), 2),
        "humidity_percent": round(56.0 + rng.uniform(-1.5, 1.5), 1),
        "motor_status": motor_status,
        "sensor_status": sensor_status,
        "simulation_session_id": cfg["session_id"],
        "initial_soc_hint": round(soc, 2) if step == 0 else None,
    }
    return payload, new_soc


async def _simulator_loop(app: Any, cfg: Dict[str, Any]) -> None:
    settings = get_settings()
    rng = random.Random(cfg.get("random_seed", 42))
    soc = float(cfg.get("starting_soc", 85.0))
    interval = float(cfg.get("sampling_interval_sec", 2.0))
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://batterychain.local") as client:
        while _sim_state.status == "running":
            if _sim_state.paused:
                await asyncio.sleep(0.4)
                continue

            scenario = cfg.get("scenario_name", "normal_operation")
            if scenario == "device_disconnection" and _sim_state.step >= 3:
                await asyncio.sleep(interval)
                _sim_state.step += 1
                continue

            payload, soc = _compute_sim_step(cfg, _sim_state.step, rng, soc)
            try:
                await client.post(
                    "/api/v1/iot/telemetry",
                    json=payload,
                    headers={"X-Simulator-Key": settings.SIMULATOR_API_KEY},
                )
            except Exception as exc:
                logger.warning(f"Simulator REST push failed: {exc}")

            _sim_state.step += 1
            await asyncio.sleep(interval)


@router.get("/api/v1/simulator/scenarios")
def list_scenarios(user: Profile = Depends(get_current_user)):
    return {"scenarios": SCENARIOS}


@router.get("/api/v1/simulator/status")
def get_simulator_status(user: Profile = Depends(get_current_user)):
    return {
        "status": _sim_state.status,
        "paused": _sim_state.paused,
        "session_id": str(_sim_state.session_id) if _sim_state.session_id else None,
        "battery_id": _sim_state.battery_id,
        "step": _sim_state.step,
        "config": _sim_state.config,
    }


@router.post("/api/v1/simulator/start")
async def start_simulator(
    payload: SimulatorStartRequest,
    request: Request,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if _sim_state.task and not _sim_state.task.done():
        _sim_state.status = "stopped"
        _sim_state.task.cancel()

    battery = (
        resolve_battery(db, str(payload.battery_id))
        if payload.battery_id
        else db.query(Battery).order_by(Battery.created_at.asc()).first()
    )
    if battery is None:
        raise HTTPException(status_code=404, detail="No registered battery found for simulation.")

    session = SimulationSession(
        scenario_name=payload.scenario_name,
        configuration=payload.model_dump(mode="json"),
        started_by=user.id,
        session_status="running",
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    cfg = payload.model_dump(mode="json")
    cfg["session_id"] = str(session.id)
    cfg["battery_code"] = battery.battery_code

    _sim_state.session_id = session.id
    _sim_state.battery_id = str(battery.id)
    _sim_state.status = "running"
    _sim_state.paused = False
    _sim_state.step = 0
    _sim_state.config = cfg
    _sim_state.task = asyncio.create_task(_simulator_loop(request.app, cfg))

    await ws_hub.broadcast(str(battery.id), "simulation_state", {"status": "running", "scenario": payload.scenario_name})
    return {"status": "running", "session_id": str(session.id), "battery_code": battery.battery_code}


@router.post("/api/v1/simulator/pause")
async def pause_simulator(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    if _sim_state.status != "running":
        raise HTTPException(status_code=400, detail="Simulator is not running.")
    _sim_state.paused = True
    if _sim_state.session_id:
        s = db.query(SimulationSession).filter(SimulationSession.id == _sim_state.session_id).first()
        if s:
            s.session_status = "paused"
            db.commit()
    if _sim_state.battery_id:
        await ws_hub.broadcast(_sim_state.battery_id, "simulation_state", {"status": "paused"})
    return {"status": "paused"}


@router.post("/api/v1/simulator/resume")
async def resume_simulator(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    if _sim_state.status != "running":
        raise HTTPException(status_code=400, detail="Simulator is not active.")
    _sim_state.paused = False
    if _sim_state.session_id:
        s = db.query(SimulationSession).filter(SimulationSession.id == _sim_state.session_id).first()
        if s:
            s.session_status = "running"
            db.commit()
    if _sim_state.battery_id:
        await ws_hub.broadcast(_sim_state.battery_id, "simulation_state", {"status": "running"})
    return {"status": "running"}


@router.post("/api/v1/simulator/stop")
async def stop_simulator(user: Profile = Depends(get_current_user), db: Session = Depends(get_db)):
    _sim_state.status = "stopped"
    _sim_state.paused = False
    if _sim_state.task and not _sim_state.task.done():
        _sim_state.task.cancel()
    if _sim_state.session_id:
        s = db.query(SimulationSession).filter(SimulationSession.id == _sim_state.session_id).first()
        if s:
            s.session_status = "stopped"
            s.end_time = datetime.now(timezone.utc)
            db.commit()
    if _sim_state.battery_id:
        await ws_hub.broadcast(_sim_state.battery_id, "simulation_state", {"status": "stopped"})
    return {"status": "stopped"}


# --- Historical Telemetry Replay ---
class ReplayCsvPoint(BaseModel):
    timestamp: datetime
    voltage_v: float
    current_a: float
    battery_temperature_c: float
    ambient_temperature_c: Optional[float] = 25.0
    humidity_percent: Optional[float] = 50.0


class ReplayStartRequest(BaseModel):
    battery_id: str
    source_type: str = "stored"  # stored | csv
    points: Optional[List[ReplayCsvPoint]] = None


@router.post("/api/v1/replay/start")
def start_historical_replay(
    payload: ReplayStartRequest,
    user: Profile = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    battery = resolve_battery(db, payload.battery_id)
    if payload.source_type == "csv" and payload.points:
        inserted = 0
        for idx, pt in enumerate(payload.points[:500]):
            ts = pt.timestamp if pt.timestamp.tzinfo else pt.timestamp.replace(tzinfo=timezone.utc)
            msg_id = f"replay-csv-{battery.battery_code}-{int(ts.timestamp())}-{idx}"
            if db.query(Telemetry).filter(Telemetry.message_id == msg_id).first() is None:
                db.add(
                    Telemetry(
                        battery_id=battery.id,
                        message_id=msg_id,
                        timestamp=ts,
                        voltage_v=pt.voltage_v,
                        current_a=pt.current_a,
                        battery_temperature_c=pt.battery_temperature_c,
                        ambient_temperature_c=pt.ambient_temperature_c,
                        humidity_percent=pt.humidity_percent,
                        power_w=round(pt.voltage_v * pt.current_a, 4),
                        motor_status="unknown",
                        data_source="replay",
                        sensor_status="healthy",
                    )
                )
                inserted += 1
        db.commit()
        _replay_state.update({"status": "completed", "points_replayed": inserted, "battery_id": str(battery.id)})
        return {"status": "replayed", "data_source": "replay", "points_loaded": inserted}

    rows = (
        db.query(Telemetry)
        .filter(Telemetry.battery_id == battery.id)
        .order_by(Telemetry.timestamp.asc())
        .limit(300)
        .all()
    )
    _replay_state.update({"status": "ready", "points_replayed": len(rows), "battery_id": str(battery.id)})
    return {"status": "ready", "data_source": "replay", "points_available": len(rows), "points": rows}


@router.get("/api/v1/replay/status")
def get_replay_status(user: Profile = Depends(get_current_user)):
    return _replay_state
