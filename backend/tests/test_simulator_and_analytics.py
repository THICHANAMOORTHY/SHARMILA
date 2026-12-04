from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.analytics.engine import compute_instantaneous_power_w, compute_measured_soh
from app.lifecycle.state_machine import validate_stage_transition
from simulator.battery_simulator import BatterySimulator, SimulatorConfig


def test_power_and_measured_soh_calculations():
    assert compute_instantaneous_power_w(7.4, 1.5) == 11.1
    assert compute_instantaneous_power_w(None, 1.5) is None
    assert compute_measured_soh(1.98, 2.2) == 90.0


def test_lifecycle_state_machine_guards():
    validate_stage_transition("Manufactured", "In Distribution", "manufacturer")
    try:
        validate_stage_transition("Manufactured", "Recycled", "manufacturer")
        assert False, "Should reject invalid transition"
    except ValueError:
        pass

    try:
        validate_stage_transition("Retired", "Recycled", "ev_owner")
        assert False, "EV owner should not be allowed to recycle"
    except PermissionError:
        pass


def test_simulator_reproducible_seed_and_scenarios():
    sim_a = BatterySimulator(SimulatorConfig(scenario_name="normal_operation", random_seed=123))
    sim_b = BatterySimulator(SimulatorConfig(scenario_name="normal_operation", random_seed=123))
    p_a = sim_a.next_payload()
    p_b = sim_b.next_payload()
    assert p_a is not None and p_b is not None
    assert p_a["voltage_v"] == p_b["voltage_v"]
    assert p_a["current_a"] == p_b["current_a"]

    # High current scenario exceeds 4.4A pack limit
    sim_hc = BatterySimulator(SimulatorConfig(scenario_name="high_current", random_seed=42))
    p_hc = sim_hc.next_payload()
    assert p_hc is not None and p_hc["current_a"] > 4.4
    assert p_hc["motor_status"] == "stalled"
