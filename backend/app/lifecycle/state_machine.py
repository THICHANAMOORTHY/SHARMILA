from __future__ import annotations

from typing import Dict, Set

LIFECYCLE_STAGES = [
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

ALLOWED_TRANSITIONS: Dict[str, Set[str]] = {
    "Manufactured": {"In Distribution", "Assigned to EV Owner", "Retired"},
    "In Distribution": {"Assigned to EV Owner", "In Operation", "Retired"},
    "Assigned to EV Owner": {"In Operation", "Under Maintenance", "Second-Life Assessment", "Retired"},
    "In Operation": {"Under Maintenance", "Second-Life Assessment", "Retired"},
    "Under Maintenance": {"Returned to Operation", "Second-Life Assessment", "Retired"},
    "Returned to Operation": {"In Operation", "Under Maintenance", "Second-Life Assessment", "Retired"},
    "Second-Life Assessment": {"Second-Life Operation", "Retired", "Recycled"},
    "Second-Life Operation": {"Under Maintenance", "Retired", "Recycled"},
    "Retired": {"Second-Life Assessment", "Recycled"},
    "Recycled": set(),  # Terminal stage
}

STAGE_ALLOWED_ROLES: Dict[str, Set[str]] = {
    "Manufactured": {"administrator", "manufacturer"},
    "In Distribution": {"administrator", "manufacturer", "distributor"},
    "Assigned to EV Owner": {"administrator", "distributor", "manufacturer"},
    "In Operation": {"administrator", "ev_owner", "distributor", "service_centre"},
    "Under Maintenance": {"administrator", "service_centre", "ev_owner"},
    "Returned to Operation": {"administrator", "service_centre"},
    "Second-Life Assessment": {"administrator", "service_centre", "ev_owner"},
    "Second-Life Operation": {"administrator", "service_centre", "distributor"},
    "Retired": {"administrator", "service_centre", "ev_owner", "recycler"},
    "Recycled": {"administrator", "recycler"},
}


def validate_stage_transition(current_stage: str, new_stage: str, actor_role: str) -> None:
    if new_stage not in ALLOWED_TRANSITIONS:
        raise ValueError(f"Unknown lifecycle stage: {new_stage}")
    if current_stage == new_stage:
        raise ValueError(f"Battery is already in stage '{current_stage}'.")
    if new_stage not in ALLOWED_TRANSITIONS.get(current_stage, set()):
        raise ValueError(
            f"Invalid lifecycle transition from '{current_stage}' to '{new_stage}'."
        )
    allowed_roles = STAGE_ALLOWED_ROLES.get(new_stage, set())
    if actor_role not in allowed_roles:
        raise PermissionError(
            f"Role '{actor_role}' is not authorized to transition a battery to '{new_stage}'."
        )
