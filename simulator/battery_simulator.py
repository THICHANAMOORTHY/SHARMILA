from __future__ import annotations

import argparse
import math
import os
import random
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, Optional

import httpx
from dotenv import load_dotenv

load_dotenv()

SCENARIO_LIST = [
    "normal_operation",
    "battery_charging",
    "battery_discharging",
    "dc_motor_startup",
    "variable_motor_load",
    "low_soc",
    "abnormal_voltage_sag",
    "high_current",
    "elevated_temperature",
    "sensor_failure",
    "device_disconnection",
    "intermittent_network",
    "accelerated_degradation",
    "maintenance_required",
    "rfid_scan",
    "second_life_demo",
]


@dataclass
class SimulatorConfig:
    api_base_url: str = os.getenv("VITE_API_BASE_URL", "http://localhost:8000")
    simulator_api_key: str = os.getenv("SIMULATOR_API_KEY", "dev-simulator-key")
    device_code: str = "SIM-001"
    battery_code: str = "BAT-2026-0001"
    scenario_name: str = "normal_operation"
    starting_soc: float = 85.0
    battery_capacity_ah: float = 2.2
    sampling_interval_sec: float = 2.0
    load_current_a: float = 0.85
    ambient_temperature_c: float = 27.5
    motor_state: str = "running"
    accelerated_factor: float = 1.0
    random_seed: int = 42
    max_steps: int = 0  # 0 = run until stopped


class BatterySimulator:
    """Physics-informed 2S 7.4V 2200mAh Li-ion + DC motor simulator."""

    def __init__(self, config: SimulatorConfig) -> None:
        self.cfg = config
        self.rng = random.Random(config.random_seed)
        self.soc = config.starting_soc
        self.step_count = 0
        self.session_id = str(uuid.uuid4())
        self._buffer: list[Dict[str, Any]] = []
        self._paused = False
        self._stopped = False

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def stop(self) -> None:
        self._stopped = True

    def next_payload(self) -> Optional[Dict[str, Any]]:
        scenario = self.cfg.scenario_name
        if scenario == "device_disconnection" and self.step_count >= 3:
            self.step_count += 1
            return None

        dt = self.cfg.sampling_interval_sec * self.cfg.accelerated_factor
        current_a = self.cfg.load_current_a + self.rng.uniform(-0.04, 0.04)
        motor_status = self.cfg.motor_state
        sensor_status = "healthy"
        temp_offset = 2.5 + 0.05 * min(self.step_count, 50)
        internal_r = 0.14

        if scenario == "battery_charging":
            current_a = -abs(self.cfg.load_current_a or 1.1) + self.rng.uniform(-0.02, 0.02)
            motor_status = "off"
        elif scenario == "battery_discharging":
            current_a = abs(self.cfg.load_current_a or 1.2)
            motor_status = "running"
        elif scenario == "dc_motor_startup":
            is_inrush = self.step_count % 10 < 2
            current_a = 3.2 if is_inrush else 0.9
            motor_status = "starting" if is_inrush else "running"
        elif scenario == "variable_motor_load":
            current_a = max(0.2, 1.1 + 0.85 * math.sin(self.step_count * 0.45))
            motor_status = "running"
        elif scenario == "low_soc":
            self.soc = min(self.soc, max(4.0, 15.0 - self.step_count * 0.3))
        elif scenario == "abnormal_voltage_sag":
            current_a = 2.3
            internal_r = 0.45
        elif scenario == "high_current":
            current_a = 5.0 + self.rng.uniform(-0.1, 0.1)
            motor_status = "stalled"
        elif scenario == "elevated_temperature":
            temp_offset = 19.0 + min(self.step_count * 0.6, 12.0)
        elif scenario == "sensor_failure":
            sensor_status = "fault"
        elif scenario == "accelerated_degradation":
            internal_r = 0.38
            temp_offset = 14.0
        elif scenario == "maintenance_required":
            internal_r = 0.35
            temp_offset = 16.0
        elif scenario == "second_life_demo":
            current_a = 0.35
            motor_status = "running"

        self.soc = max(0.0, min(100.0, self.soc - 100.0 * (current_a * dt) / (3600.0 * self.cfg.battery_capacity_ah)))
        ocv = 6.0 + 2.4 * (self.soc / 100.0)
        voltage_v = max(5.2, min(8.6, ocv - current_a * internal_r + self.rng.uniform(-0.015, 0.015)))
        batt_temp = self.cfg.ambient_temperature_c + temp_offset + self.rng.uniform(-0.2, 0.2)

        payload: Dict[str, Any] = {
            "device_id": self.cfg.device_code,
            "battery_id": self.cfg.battery_code,
            "message_id": f"simcli-{self.session_id}-{self.step_count}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "voltage_v": None if (scenario == "sensor_failure" and self.step_count % 3 == 0) else round(voltage_v, 4),
            "current_a": round(current_a, 4),
            "battery_temperature_c": round(batt_temp, 2),
            "ambient_temperature_c": round(self.cfg.ambient_temperature_c + self.rng.uniform(-0.2, 0.2), 2),
            "humidity_percent": round(56.0 + self.rng.uniform(-1.5, 1.5), 1),
            "motor_status": motor_status,
            "sensor_status": sensor_status,
            "initial_soc_hint": round(self.soc, 2) if self.step_count == 0 else None,
        }
        self.step_count += 1
        return payload

    def run(self) -> None:
        url = f"{self.cfg.api_base_url.rstrip('/')}/api/v1/iot/telemetry"
        batch_url = f"{self.cfg.api_base_url.rstrip('/')}/api/v1/iot/telemetry/batch"
        headers = {"X-Simulator-Key": self.cfg.simulator_api_key}

        with httpx.Client(timeout=10.0) as client:
            while not self._stopped:
                if self.cfg.max_steps > 0 and self.step_count >= self.cfg.max_steps:
                    break
                if self._paused:
                    time.sleep(0.5)
                    continue

                payload = self.next_payload()
                if payload is not None:
                    if self.cfg.scenario_name == "intermittent_network" and self.step_count % 3 != 0:
                        self._buffer.append(payload)
                        print(f"[SIM] Buffered point #{self.step_count} (intermittent network)")
                    else:
                        if self._buffer:
                            self._buffer.append(payload)
                            resp = client.post(batch_url, json=self._buffer, headers=headers)
                            print(f"[SIM] Flushed batch ({len(self._buffer)} pts) -> {resp.status_code}")
                            self._buffer.clear()
                        else:
                            resp = client.post(url, json=payload, headers=headers)
                            print(f"[SIM] Step {self.step_count} V={payload['voltage_v']} I={payload['current_a']} -> {resp.status_code}")

                time.sleep(self.cfg.sampling_interval_sec)


def main() -> None:
    parser = argparse.ArgumentParser(description="BatteryChain AI Standalone Battery Simulator")
    parser.add_argument("--api-url", default=os.getenv("VITE_API_BASE_URL", "http://localhost:8000"))
    parser.add_argument("--battery", default="BAT-2026-0001")
    parser.add_argument("--scenario", default="normal_operation", choices=SCENARIO_LIST)
    parser.add_argument("--soc", type=float, default=85.0)
    parser.add_argument("--current", type=float, default=0.85)
    parser.add_argument("--interval", type=float, default=2.0)
    parser.add_argument("--steps", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    cfg = SimulatorConfig(
        api_base_url=args.api_url,
        battery_code=args.battery,
        scenario_name=args.scenario,
        starting_soc=args.soc,
        load_current_a=args.current,
        sampling_interval_sec=args.interval,
        max_steps=args.steps,
        random_seed=args.seed,
    )
    print(f"Starting BatteryChain AI Simulator | Scenario={cfg.scenario_name} | Battery={cfg.battery_code}")
    BatterySimulator(cfg).run()


if __name__ == "__main__":
    main()
