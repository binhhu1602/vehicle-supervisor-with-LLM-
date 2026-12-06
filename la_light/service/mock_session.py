"""MockSession: same interface and messages as SimulationSession, no SUMO and no LLM.

Layouts below were dumped from the real 3way/4way networks, so movement IDs and phase
membership match a real run. Traffic, events and metrics are synthetic.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable

from la_light.service.config import RunConfig, RunSummary
from la_light.service.messages import camera_occupancy, max_pressure, message
from la_light.service.session import AlertTracker, SessionControl, _alert

_DIR = {"r": "Right Turn", "s": "Through", "l": "Left Turn"}

MOCK_LAYOUTS: dict[str, dict] = {
    "4way": {
        "phase_movements": {
            "0": ["-E1--r", "-E1--s", "E0--r", "E0--s"],
            "1": ["-E1--l", "E0--l"],
            "2": ["-E3--r", "-E3--s", "E2--r", "E2--s"],
            "3": ["-E3--l", "E2--l"],
        },
        "permissive_movements": {"0": [], "1": [], "2": [], "3": []},
        "lanes": {
            "-E1--r": 1,
            "-E1--s": 1,
            "-E1--l": 1,
            "-E3--r": 1,
            "-E3--s": 1,
            "-E3--l": 1,
            "E0--r": 1,
            "E0--s": 1,
            "E0--l": 1,
            "E2--r": 1,
            "E2--s": 1,
            "E2--l": 1,
        },
        "emergency_movement": "E0--l",
        "accident_lane": ("-E1", 1),
        "failed_detector": "E2--s",
    },
    "3way": {
        "phase_movements": {"0": ["-E1--r", "-E1--s"], "1": ["E0--l", "E0--s"], "2": ["E2--l", "E2--r"]},
        "permissive_movements": {"0": ["-E1--r"], "1": [], "2": []},
        "lanes": {"-E1--r": 1, "-E1--s": 2, "E0--s": 2, "E0--l": 1, "E2--r": 1, "E2--l": 2},
        "emergency_movement": "E0--l",
        "accident_lane": ("-E1", 1),
        "failed_detector": "E0--s",
    },
}


def _lane_ids(lanes: dict[str, int]) -> dict[str, list[str]]:
    """Number each edge's lanes right-to-left (r, s, l) from 1, as in the real networks
    (e.g. 4way -E1--r -> -E1_1, -E1--s -> -E1_2, -E1--l -> -E1_3)."""
    result: dict[str, list[str]] = {}
    for edge in sorted({m.split("--")[0] for m in lanes}):
        index = 1
        for turn in "rsl":
            movement = f"{edge}--{turn}"
            if movement in lanes:
                result[movement] = [f"{edge}_{index + i}" for i in range(lanes[movement])]
                index += lanes[movement]
    return result


def mock_static(scenario: str, controller: str, observation_source: str) -> dict:
    spec = MOCK_LAYOUTS[scenario]
    movements = sorted(spec["lanes"])
    return {
        "scenario": scenario,
        "controller": controller,
        "observation_source": observation_source,
        "phase_count": len(spec["phase_movements"]),
        "phase_movements": spec["phase_movements"],
        "permissive_movements": spec["permissive_movements"],
        "movements": movements,
        "layout": {
            m: {
                "direction": _DIR[m[-1]],
                "number_of_lanes": spec["lanes"][m],
                "lane_ids": _lane_ids(spec["lanes"])[m],
                "connection": None,
            }
            for m in movements
        },
        "control_constraints": {
            "junction_id": "J1",
            "action_type": "choose_next_phase",
            "decision_interval_seconds": 5,
            "yellow_time_seconds": 3,
            "phase_ids": [int(p) for p in spec["phase_movements"]],
        },
        "mock": True,
    }


class MockSession:
    """Drop-in replacement for SimulationSession (README_DOAN.md, NFR01)."""

    def __init__(
        self,
        config: RunConfig,
        on_event: Callable[[dict], None],
        step_seconds: float = 0.5,
        default_num_seconds: int = 600,
        seed: int = 7,
    ) -> None:
        if config.observation_source != "detector" and config.camera_observation_provider is None:
            raise ValueError(f"observation_source {config.observation_source!r} requires a camera")
        self.config = config
        self.on_event = on_event
        self.step_seconds = step_seconds
        self.num_seconds = config.num_seconds or default_num_seconds
        self.rng = random.Random(seed)
        self.control = SessionControl()
        self.alerts = AlertTracker()

    def pause(self) -> None:
        self.control.pause()

    def resume(self) -> None:
        self.control.resume()

    def override_phase(self, phase_id: int, hold_steps: int, user_id: str) -> None:
        self.control.override_phase(phase_id, hold_steps, user_id)

    def clear_override(self) -> None:
        self.control.clear_override()

    def stop(self) -> None:
        self._emit("run.status", {"status": "stopping", "error": None})
        self.control.stop()

    def _emit(self, msg_type: str, data: dict) -> None:
        self.on_event(message(msg_type, self.config.run_id, data))

    def _occupancy(self, sim_time: float, phase_id: int, phase_movements: dict, base: dict) -> dict:
        served = set(phase_movements.get(str(phase_id), []))
        for movement in base:
            demand = 6 + 5 * math.sin(sim_time / 60 + hash(movement) % 7) + self.rng.uniform(0, 4)
            base[movement] = max(0.0, base[movement] + demand * 0.4 - (14 if movement in served else 0))
            base[movement] = min(base[movement], 95.0)
        return base

    def run(self) -> RunSummary:
        cfg = self.config
        spec = MOCK_LAYOUTS[cfg.scenario]
        static = mock_static(cfg.scenario, cfg.controller, cfg.observation_source)
        phase_movements = static["phase_movements"]
        phase_num = static["phase_count"]
        occ = {m: self.rng.uniform(5, 30) for m in static["movements"]}
        counters = {"steps": 0, "llm": 0, "fallbacks": 0, "overrides": 0}
        sim_time, phase_id, status, reason = 0.0, 0, "finished", "vehicles_cleared"
        delta = cfg.fixtime_green_seconds if cfg.controller == "fixtime" else 5
        self._emit("run.status", {"status": "running", "error": None})
        self._emit("run.static", static)
        while sim_time < self.num_seconds:
            self.control.wait_if_paused(
                lambda: self._emit("run.status", {"status": "paused", "error": None}),
                lambda: self._emit("run.status", {"status": "running", "error": None}),
            )
            if self.control.stopped:
                status, reason = "stopped", "stopped_by_user"
                break
            camera = cfg.camera_observation_provider() if cfg.camera_observation_provider else None
            occ = self._occupancy(sim_time, phase_id, phase_movements, occ)
            failed = spec["failed_detector"] if 300 <= sim_time < 350 else None
            detector_occ = {m: (None if m == failed else round(v, 2)) for m, v in occ.items()}
            if cfg.observation_source == "camera":
                cam = camera_occupancy(camera)
                occupancy = {m: cam.get(m) for m in static["movements"]}
            else:
                occupancy = detector_occ
            emergency = []
            if 20 <= sim_time < 70:
                movement = spec["emergency_movement"]
                emergency.append(
                    {
                        "id": "ambulance_00",
                        "vehicle_type": "ambulance",
                        "movement_id": movement,
                        "distance_to_junction_m": round(max(0.0, 150 - (sim_time - 20) * 3), 1),
                        "speed_mps": 8.0,
                        "waiting_time_s": 0.0,
                        "priority": 1,
                        "serving_phases": [int(p) for p, ms in phase_movements.items() if movement in ms],
                        "eligible_phases": [int(p) for p, ms in phase_movements.items() if movement in ms],
                    }
                )
            accidents = []
            if 150 <= sim_time < 200:
                edge, lane = spec["accident_lane"]
                affected = [
                    m
                    for m in static["movements"]
                    if m.startswith(edge + "--") and f"{edge}_{lane}" in static["layout"][m]["lane_ids"]
                ]
                accidents.append(
                    {
                        "id": "accident_01",
                        "edge_id": edge,
                        "lane_id": f"{edge}_{lane}",
                        "lane_index": lane,
                        "type": "parked_car",
                        "inserted": True,
                        "affected_movements": affected,
                    }
                )
            state = {
                "sim_time": sim_time,
                "current_phase_id": phase_id,
                "occupancy": occupancy,
                "occupancy_source": "camera" if cfg.observation_source == "camera" else "detector",
                "detector_state": {
                    m: ("Not Work" if m == failed else "Work")
                    for m in static["movements"]
                    if m.endswith("--s") or m.endswith("--l")
                },
                "emergency_vehicles": emergency,
                "accidents": accidents,
                "blocked_movements": [],
                "camera": camera,
            }
            self._emit("step.state", state)
            for alert in self.alerts.check(state):
                self._emit("event.alert", alert)

            mp_phase_id, scores = max_pressure(phase_movements, occupancy)
            override = self.control.take_override()
            tool_calls: list[dict] = []
            llm_latency = 0.0
            if override is not None:
                new_phase, source = override["phase_id"] % phase_num, "manual_override"
                explanation = f"Operator override by {override['user_id']}"
                counters["overrides"] += 1
            elif cfg.controller == "fixtime":
                new_phase, source = counters["steps"] % phase_num, "fixtime"
                explanation = f"Fixed cycle, {delta}s green per phase."
            elif cfg.controller == "manual":
                new_phase, source, explanation = phase_id, "manual", "Manual mode: holding phase."
            elif cfg.controller == "maxpressure":
                new_phase, source = mp_phase_id, "maxpressure"
                explanation = "Max-Pressure: highest summed occupancy."
            else:
                source, llm_latency = "llm", round(self.rng.uniform(800, 2500), 1)
                if emergency:
                    new_phase = emergency[0]["serving_phases"][0]
                    explanation = (
                        f"Ambulance on {emergency[0]['movement_id']} "
                        f"{emergency[0]['distance_to_junction_m']} m away; phase {new_phase} serves it."
                    )
                    tool_calls.append(
                        {"name": "get_emergency_vehicles", "arguments": {}, "success": True, "latency_ms": 2.1}
                    )
                elif failed:
                    new_phase = mp_phase_id
                    explanation = f"Detector {failed} missing; following MP and recent history."
                    tool_calls.append(
                        {"name": "get_sensor_status", "arguments": {}, "success": True, "latency_ms": 1.4}
                    )
                else:
                    new_phase = mp_phase_id
                    explanation = f"Phase {new_phase} has highest occupancy ({scores.get(str(new_phase), 0):.1f}%)."
                if self.rng.random() < 0.03:
                    source, new_phase = "traditional_fallback", mp_phase_id
                    explanation, tool_calls = "LLM returned no valid phase; used Max-Pressure.", []
                    counters["fallbacks"] += 1
                    self._emit(
                        "event.alert", _alert("warning", "LLM_FALLBACK", explanation, {"step": counters["steps"]})
                    )
                counters["llm"] += source == "llm"
            phase_id = new_phase
            self._emit(
                "step.decision",
                {
                    "step": counters["steps"],
                    "sim_time": sim_time,
                    "phase_id": phase_id,
                    "source": source,
                    "explanation": explanation,
                    "mp_phase_id": mp_phase_id,
                    "matches_mp": phase_id == mp_phase_id,
                    "tool_calls": tool_calls,
                    "llm_latency_ms": llm_latency,
                    "decision_latency_ms": llm_latency + 3.0,
                    "override": None
                    if override is None
                    else {"user_id": override["user_id"], "remaining_steps": override["remaining_steps"]},
                },
            )
            if self.step_seconds:
                time.sleep(self.step_seconds)
            sim_time += delta + 3
            counters["steps"] += 1
        else:
            reason = "time_limit" if cfg.num_seconds else "vehicles_cleared"
        summary = RunSummary(
            run_id=cfg.run_id,
            status=status,
            final_sim_time=sim_time,
            steps=counters["steps"],
            llm_decisions=counters["llm"],
            fallbacks=counters["fallbacks"],
            overrides=counters["overrides"],
            tripinfo_path=None,
            termination_reason=reason,
            metrics=self._fake_metrics(cfg.controller),
        )
        self._emit("run.status", {"status": status, "error": None})
        self._emit("run.summary", summary.to_dict())
        return summary

    def _fake_metrics(self, controller: str) -> dict:
        """Synthetic metrics in the same shape as analyze_tsc_results.summarize_tripinfo."""
        factor = {"llm": 0.85, "maxpressure": 1.0, "fixtime": 1.25, "manual": 1.4}[controller]
        special_factor = {"llm": 0.6, "maxpressure": 1.0, "fixtime": 1.3, "manual": 1.2}[controller]

        def group(vehicles: int, travel: float, wait: float) -> dict:
            return {
                "vehicles": vehicles,
                "completed": vehicles,
                "unfinished": 0,
                "completion_rate": 1.0,
                "travel_time": {"avg": round(travel, 3)},
                "duration": {"avg": round(travel, 3)},
                "waitingTime": {"avg": round(wait, 3)},
                "timeLoss": {"avg": round(wait * 1.2, 3)},
                "observed_waiting_time_all_vehicles": {"avg": round(wait, 3)},
            }

        regular = group(420, 58 * factor + self.rng.uniform(-2, 2), 21 * factor + self.rng.uniform(-1, 1))
        special = group(2, 41 * special_factor, 9 * special_factor)
        return {"mock": True, "all": regular, "regular": regular, "special": special, "special_vehicles": []}
