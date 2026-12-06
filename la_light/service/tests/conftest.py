"""Fake environment and fake OpenAI client so the service layer is testable without SUMO/LLM."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import jsonschema
import pytest

from la_light.service.mock_session import MOCK_LAYOUTS, mock_static

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "contracts" / "ws_messages.schema.json"


@pytest.fixture(scope="session")
def ws_validator():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return jsonschema.Draft202012Validator(schema)


class FakeEnv:
    """Implements the env API used by SimulationSession and TSCToolsAdapter (4way layout)."""

    def __init__(self, steps: int = 6, emergency_at: int = 2, failure_at: int | None = None):
        static = mock_static("4way", "maxpressure", "detector")
        self.static = static
        self.max_steps = steps
        self.emergency_at = emergency_at
        self.failure_at = failure_at
        self.step_count = 0
        self.phase = 0
        self.actions: list[int] = []
        self.closed = False
        self.unwrapped = SimpleNamespace(trip_info=None)
        self._la_phase_num = static["phase_count"]

    # lifecycle
    def reset(self):
        self.step_count = 0
        return {}, {"step_time": 0}

    def step(self, action: int):
        self.actions.append(action)
        self.phase = action
        self.step_count += 1
        done = self.step_count >= self.max_steps
        return (
            {},
            done,
            False,
            {"step_time": self.step_count * 5.0, "termination_reason": "vehicles_cleared" if done else None},
        )

    def close(self):
        self.closed = True

    # static info
    def get_signal_phase_structure(self):
        return {
            f"Phase {p}": {"phase_id": int(p), "movements": ms, "permissive_movements": []}
            for p, ms in self.static["phase_movements"].items()
        }

    def get_intersection_layout(self):
        return {
            m: {
                "direction": info["direction"],
                "number_of_lanes": info["number_of_lanes"],
                "lane_ids": info["lane_ids"],
                "connection": None,
            }
            for m, info in self.static["layout"].items()
        }

    def get_available_actions(self):
        return [f"Phase-{i}" for i in range(self._la_phase_num)]

    def get_control_constraints(self):
        return self.static["control_constraints"]

    # dynamic info
    def get_current_phase(self):
        return f"Phase-{self.phase}"

    def _failed(self):
        return self.failure_at is not None and self.step_count >= self.failure_at

    def get_current_occupancy(self):
        occ = {m: f"{10.0 + i}%" for i, m in enumerate(self.static["movements"])}
        occ["-E3--l"] = "60.0%"  # phase 3 has the highest pressure
        if self._failed():
            occ["E2--s"] = "-1"
        return occ

    def get_previous_occupancy(self):
        return self.get_current_occupancy()

    def get_traditional_decision(self):
        return {"phase_scores": {}, "recommended_phase": "Phase-3"}

    def get_emergency_vehicles(self):
        if self.step_count < self.emergency_at:
            return []
        return [
            {
                "id": "ambulance_00",
                "vehicle_type": "ambulance",
                "movement_id": "E0--l",
                "distance_to_junction_m": 50.0,
                "speed_mps": 5.0,
                "waiting_time_s": 0.0,
                "serving_phases": [1],
                "eligible_phases": [1],
                "priority": 1,
            }
        ]

    def get_junction_situation(self):
        return {
            "rescue_movements": None,
            "movement_access": {},
            "detector_state": {
                m: ("Not Work" if self._failed() and m == "E2--s" else "Work")
                for m in self.static["movements"]
                if m[-1] in "sl"
            },
            "emergency_vehicles": self.get_emergency_vehicles(),
            "accident_details": [],
            "blocked_lanes": [],
            "movement_impacts": {},
            "blocked_movements": [],
        }

    def get_movement_details(self, movement_id):
        return {"movement_id": movement_id, "lanes": []}


@pytest.fixture
def fake_env():
    return FakeEnv()


class FakeLLM:
    """Mimics openai.OpenAI().chat.completions.create with a scripted list of replies."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.requests.append(request)
        reply = self.replies.pop(0) if self.replies else '{"decision": 0, "explanation": "default"}'
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, dict):  # tool call
            call = SimpleNamespace(
                id="call_1", function=SimpleNamespace(name=reply["tool"], arguments=json.dumps(reply.get("args", {})))
            )
            msg = SimpleNamespace(content="", tool_calls=[call], reasoning_content=None)
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason="tool_calls", message=msg)])
        msg = SimpleNamespace(content=reply, tool_calls=None, reasoning_content=None)
        return SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=msg)])


@pytest.fixture
def fake_llm_factory():
    def make(replies):
        llm = FakeLLM(replies)
        return llm, (lambda settings: llm)

    return make


__all__ = ["FakeEnv", "FakeLLM", "MOCK_LAYOUTS"]
