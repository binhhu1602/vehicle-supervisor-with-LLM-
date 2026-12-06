"""Build the WebSocket messages defined in contracts/ws_messages.schema.json."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from la_light.llm.tools import normalize_occupancy
from la_light.runtime import parse_phase_id


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def message(msg_type: str, run_id: str, data: dict) -> dict:
    return {"type": msg_type, "run_id": run_id, "ts": utc_now(), "data": data}


def phase_movements_from_structure(structure: dict) -> dict[str, list[str]]:
    """{'Phase 0': {'phase_id': 0, 'movements': [...]}} -> {'0': [...]}"""
    return {str(info["phase_id"]): list(info["movements"]) for info in structure.values()}


def mp_phase_movements(env: Any) -> dict[str, list[str]]:
    """Movements the core Max-Pressure counts per phase (env.phase2movements: protected
    movements only). Falls back to the full phase structure for envs without it."""
    phase2movements = getattr(env, "phase2movements", None)
    if isinstance(phase2movements, dict) and phase2movements:
        return {str(phase): list(movements) for phase, movements in phase2movements.items()}
    return phase_movements_from_structure(env.get_signal_phase_structure())


def max_pressure(
    phase_movements: dict[str, list[str]], occupancy: dict[str, float | None]
) -> tuple[int, dict[str, float]]:
    """Sum known occupancy per phase; unknown readings are omitted (like the core MP)."""
    scores = {
        phase: round(sum(occupancy.get(m) or 0.0 for m in movements), 3) for phase, movements in phase_movements.items()
    }
    if not scores:
        return 0, {}
    best = max(scores, key=lambda phase: scores[phase])
    return int(best), scores


def camera_occupancy(camera: dict | None) -> dict[str, float | None]:
    if not camera or camera.get("status") == "offline":
        return {}
    return {movement: info.get("occupancy_est") for movement, info in camera.get("movements", {}).items()}


def build_static(env: Any, scenario: str, controller: str, observation_source: str) -> dict:
    structure = env.get_signal_phase_structure()
    layout = env.get_intersection_layout()
    phase_movements = phase_movements_from_structure(structure)
    return {
        "scenario": scenario,
        "controller": controller,
        "observation_source": observation_source,
        "phase_count": len(phase_movements),
        "phase_movements": phase_movements,
        "permissive_movements": {
            str(info["phase_id"]): list(info.get("permissive_movements", [])) for info in structure.values()
        },
        "movements": sorted(layout),
        "layout": {
            movement: {
                "direction": info.get("direction"),
                "number_of_lanes": info.get("number_of_lanes"),
                "lane_ids": info.get("lane_ids", []),
                "connection": list(info["connection"]) if info.get("connection") else None,
            }
            for movement, info in layout.items()
        },
        "control_constraints": env.get_control_constraints(),
    }


def build_state(env: Any, sim_time: float, observation_source: str, camera: dict | None) -> dict:
    situation = env.get_junction_situation()
    detector_occ = normalize_occupancy(env.get_current_occupancy())
    if observation_source == "camera":
        occupancy, source = camera_occupancy(camera), "camera"
        for movement in detector_occ:
            occupancy.setdefault(movement, None)
    else:
        occupancy, source = detector_occ, "detector"
    accidents = [
        {
            "id": item["id"],
            "edge_id": item["edge_id"],
            "lane_id": item["lane_id"],
            "lane_index": item["lane_index"],
            "type": item["type"],
            "inserted": item["inserted"],
            "affected_movements": item["affected_movements"],
        }
        for item in situation.get("accident_details", [])
    ]
    emergency = [
        {
            "id": vehicle["id"],
            "vehicle_type": vehicle.get("vehicle_type"),
            "movement_id": vehicle.get("movement_id"),
            "distance_to_junction_m": vehicle.get("distance_to_junction_m"),
            "speed_mps": vehicle.get("speed_mps"),
            "waiting_time_s": vehicle.get("waiting_time_s"),
            "serving_phases": vehicle.get("serving_phases", []),
            "eligible_phases": vehicle.get("eligible_phases", vehicle.get("serving_phases", [])),
            "priority": vehicle.get("priority", 1),
        }
        for vehicle in situation.get("emergency_vehicles", [])
    ]
    return {
        "sim_time": float(sim_time),
        "current_phase_id": parse_phase_id(env.get_current_phase()),
        "occupancy": occupancy,
        "occupancy_source": source,
        "detector_state": dict(situation.get("detector_state", {})),
        "emergency_vehicles": emergency,
        "accidents": accidents,
        "blocked_movements": list(situation.get("blocked_movements", [])),
        "camera": camera,
    }
