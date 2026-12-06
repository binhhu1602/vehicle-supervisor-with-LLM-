"""Compare runs and export their steps."""

from __future__ import annotations

import csv
import io
import json

from backend.app.models import Run, RunStep
from backend.app.schemas import CompareRow


def _avg(group: dict | None, key: str) -> float | None:
    if not group or key not in group:
        return None
    value = group[key]
    return value.get("avg") if isinstance(value, dict) else value


def compare_row(run: Run, steps: list[RunStep]) -> CompareRow:
    summary = run.summary or {}
    metrics = summary.get("metrics") or {}
    regular, special, overall = metrics.get("regular"), metrics.get("special"), metrics.get("all")
    llm_steps = [s for s in steps if s.source == "llm" and s.mp_phase_id is not None]
    return CompareRow(
        run_id=run.id,
        scenario=run.scenario,
        controller=run.controller,
        observation_source=run.observation_source,
        sim_mode=run.sim_mode,
        status=run.status,
        steps=run.steps,
        llm_decisions=summary.get("llm_decisions"),
        fallbacks=summary.get("fallbacks"),
        overrides=summary.get("overrides"),
        vehicles=overall.get("vehicles") if overall else None,
        completion_rate=overall.get("completion_rate") if overall else None,
        regular_travel_time=_avg(regular, "travel_time"),
        regular_waiting_time=_avg(regular, "waitingTime"),
        special_travel_time=_avg(special, "travel_time"),
        special_waiting_time=_avg(special, "waitingTime"),
        llm_match_mp_rate=round(sum(s.phase_id == s.mp_phase_id for s in llm_steps) / len(llm_steps), 4)
        if llm_steps
        else None,
    )


STEP_COLUMNS = [
    "step",
    "sim_time",
    "phase_id",
    "source",
    "mp_phase_id",
    "matches_mp",
    "llm_latency_ms",
    "tool_calls",
    "emergency_vehicles",
    "accidents",
    "occupancy_source",
    "occupancy",
    "explanation",
]


def step_row(step: RunStep) -> dict:
    state, decision = step.state or {}, step.decision or {}
    return {
        "step": step.step,
        "sim_time": step.sim_time,
        "phase_id": step.phase_id,
        "source": step.source,
        "mp_phase_id": step.mp_phase_id,
        "matches_mp": decision.get("matches_mp"),
        "llm_latency_ms": decision.get("llm_latency_ms"),
        "tool_calls": ";".join(call["name"] for call in decision.get("tool_calls", [])),
        "emergency_vehicles": ";".join(v["id"] for v in state.get("emergency_vehicles", [])),
        "accidents": ";".join(a["id"] for a in state.get("accidents", [])),
        "occupancy_source": state.get("occupancy_source"),
        "occupancy": json.dumps(state.get("occupancy", {}), separators=(",", ":")),
        "explanation": step.explanation,
    }


def export_csv(steps: list[RunStep]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=STEP_COLUMNS)
    writer.writeheader()
    for step in steps:
        writer.writerow(step_row(step))
    return buffer.getvalue()
