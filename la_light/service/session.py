"""SimulationSession: the LA-Light control loop with pause/stop/override and live events.

Thread model: `run()` blocks and must be called from ONE worker thread; every SUMO/TraCI
call happens there. `pause`, `resume`, `stop`, `override_phase` and `clear_override` are
safe to call from any other thread.
"""

from __future__ import annotations

import argparse
import importlib.util
import threading
from pathlib import Path
from time import perf_counter
from typing import Any
from collections.abc import Callable

from loguru import logger

from la_light.runtime import PROJECT_ROOT
from la_light.service.config import RunConfig, RunSummary
from la_light.service.controllers import Controller, DecisionContext, DecisionResult, build_controller, mp_phase
from la_light.service.messages import build_state, build_static, message

EventCallback = Callable[[dict], None]


class SessionControl:
    """Thread-safe pause/stop/override state shared by real and mock sessions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._resume = threading.Event()
        self._resume.set()
        self._stop = threading.Event()
        self._override: dict | None = None

    def pause(self) -> None:
        self._resume.clear()

    def resume(self) -> None:
        self._resume.set()

    def stop(self) -> None:
        self._stop.set()
        self._resume.set()

    @property
    def paused(self) -> bool:
        return not self._resume.is_set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def wait_if_paused(self, on_pause: Callable[[], None], on_resume: Callable[[], None]) -> None:
        if self._resume.is_set():
            return
        on_pause()
        self._resume.wait()
        if not self._stop.is_set():
            on_resume()

    def override_phase(self, phase_id: int, hold_steps: int, user_id: str) -> None:
        if phase_id < 0 or hold_steps < 1:
            raise ValueError("phase_id must be >= 0 and hold_steps >= 1")
        with self._lock:
            self._override = {"phase_id": phase_id, "remaining_steps": hold_steps, "user_id": user_id}

    def clear_override(self) -> None:
        with self._lock:
            self._override = None

    def take_override(self) -> dict | None:
        """Consume one step of the active override; returns it (with steps left after this one)."""
        with self._lock:
            if self._override is None:
                return None
            current = dict(self._override)
            self._override["remaining_steps"] -= 1
            current["remaining_steps"] = self._override["remaining_steps"]
            if self._override["remaining_steps"] <= 0:
                self._override = None
            return current


class AlertTracker:
    """Turn situation changes into `event.alert` messages (only on transitions)."""

    def __init__(self) -> None:
        self.emergency: set[str] = set()
        self.accidents: set[str] = set()
        self.failed_detectors: set[str] = set()
        self.camera_status: str | None = None

    def check(self, state: dict) -> list[dict]:
        alerts = []
        emergency = {v["id"]: v for v in state["emergency_vehicles"]}
        for vid in sorted(set(emergency) - self.emergency):
            v = emergency[vid]
            alerts.append(
                _alert(
                    "warning",
                    "EMERGENCY_APPROACHING",
                    f"{vid} ({v.get('vehicle_type')}) approaching on {v.get('movement_id')}, "
                    f"{v.get('distance_to_junction_m')} m away",
                    {"vehicle_id": vid},
                )
            )
        self.emergency = set(emergency)
        accidents = {a["id"]: a for a in state["accidents"] if a.get("inserted")}
        for aid in sorted(set(accidents) - self.accidents):
            a = accidents[aid]
            alerts.append(
                _alert(
                    "warning",
                    "ACCIDENT",
                    f"Accident {aid} blocks lane {a['lane_id']}",
                    {"accident_id": aid, "lane_id": a["lane_id"]},
                )
            )
        self.accidents = set(accidents)
        failed = {m for m, s in state["detector_state"].items() if s != "Work"}
        for movement in sorted(failed - self.failed_detectors):
            alerts.append(
                _alert(
                    "warning", "SENSOR_FAILURE", f"Detector for {movement} is not working", {"movement_id": movement}
                )
            )
        self.failed_detectors = failed
        camera = state.get("camera")
        status = camera.get("status") if camera else None
        if status == "offline" and self.camera_status != "offline":
            alerts.append(_alert("error", "CAMERA_OFFLINE", "Camera is offline; camera readings unavailable", {}))
        self.camera_status = status
        return alerts


def _alert(level: str, code: str, text: str, details: dict) -> dict:
    return {"level": level, "code": code, "message": text, "details": details}


def default_env_factory(config: RunConfig, delta_time: int) -> Any:
    from la_light.runtime import build_env

    out_dir = Path(config.output_dir) / config.run_id
    out_dir.mkdir(parents=True, exist_ok=True)
    args = argparse.Namespace(
        scenario=config.scenario,
        tls_id=config.tls_id,
        phase_num=None,
        event_config=config.event_config_path,
        gui=config.use_gui,
        trip_info=str(out_dir / "tripinfo.xml"),
    )
    env = build_env(args, num_seconds=config.num_seconds, method=config.controller, delta_time=delta_time)
    env._la_phase_num = args.phase_num
    return env


def summarize_tripinfo(tripinfo: str | None, event_config_path: str) -> dict:
    """Reuse analyze_tsc_results.summarize_tripinfo (regular vs special vehicles)."""
    if not tripinfo or not Path(tripinfo).exists():
        return {}
    spec = importlib.util.spec_from_file_location("analyze_tsc_results", PROJECT_ROOT / "analyze_tsc_results.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    from la_light.env.event_config import EventConfig

    obstacles = {event.id for event in EventConfig(event_config_path).accidents}
    return module.summarize_tripinfo(Path(tripinfo), obstacles)


class SimulationSession:
    def __init__(
        self,
        config: RunConfig,
        on_event: EventCallback,
        env_factory: Callable[[RunConfig, int], Any] | None = None,
        controller: Controller | None = None,
    ) -> None:
        config.validate()
        self.config = config
        self.on_event = on_event
        self.env_factory = env_factory or default_env_factory
        self.controller = controller or build_controller(config)
        self.control = SessionControl()
        self.alerts = AlertTracker()

    # ---- thread-safe controls -------------------------------------------------
    def pause(self) -> None:
        self.control.pause()

    def resume(self) -> None:
        self.control.resume()

    def stop(self) -> None:
        self._emit("run.status", {"status": "stopping", "error": None})
        self.control.stop()

    def override_phase(self, phase_id: int, hold_steps: int, user_id: str) -> None:
        self.control.override_phase(phase_id, hold_steps, user_id)

    def clear_override(self) -> None:
        self.control.clear_override()

    # ---- main loop --------------------------------------------------------------
    def _emit(self, msg_type: str, data: dict) -> None:
        try:
            self.on_event(message(msg_type, self.config.run_id, data))
        except Exception:  # a broken listener must not kill the simulation
            logger.exception("on_event callback failed for {}", msg_type)

    def _camera(self) -> dict | None:
        provider = self.config.camera_observation_provider
        if provider is None:
            return None
        try:
            return provider()
        except Exception as exc:
            return {"camera_id": None, "status": "offline", "error": str(exc), "movements": {}}

    def run(self) -> RunSummary:
        cfg = self.config
        counters = {"steps": 0, "llm": 0, "fallbacks": 0, "overrides": 0}
        sim_time, status, error, reason, tripinfo = 0.0, "finished", None, None, None
        env = None
        self._emit("run.status", {"status": "running", "error": None})
        try:
            env = self.env_factory(cfg, self.controller.delta_time)
            env.reset()
            phase_num = getattr(env, "_la_phase_num", None) or len(env.get_signal_phase_structure())
            tripinfo = getattr(env.unwrapped, "trip_info", None)
            self.controller.setup(env)
            self._emit("run.static", build_static(env, cfg.scenario, cfg.controller, cfg.observation_source))
            phase_id, done = 0, False
            while not done:
                self.control.wait_if_paused(
                    lambda: self._emit("run.status", {"status": "paused", "error": None}),
                    lambda: self._emit("run.status", {"status": "running", "error": None}),
                )
                if self.control.stopped:
                    status, reason = "stopped", "stopped_by_user"
                    break
                step_started = perf_counter()
                camera = self._camera()
                state = build_state(env, sim_time, cfg.observation_source, camera)
                self._emit("step.state", state)
                for alert in self.alerts.check(state):
                    self._emit("event.alert", alert)

                ctx = DecisionContext(
                    env=env,
                    step=counters["steps"],
                    sim_time=sim_time,
                    previous_phase_id=phase_id,
                    phase_num=phase_num,
                    camera=camera,
                )
                override = self.control.take_override()
                if override is not None:
                    result = DecisionResult(
                        phase_id=override["phase_id"] % phase_num,
                        source="manual_override",
                        explanation=f"Operator override by {override['user_id']}",
                        mp_phase_id=mp_phase(env, phase_num, cfg.observation_source, camera),
                    )
                    counters["overrides"] += 1
                else:
                    result = self.controller.decide(ctx)
                counters["llm"] += result.source == "llm"
                if result.source == "traditional_fallback":
                    counters["fallbacks"] += 1
                    self._emit(
                        "event.alert",
                        _alert("warning", "LLM_FALLBACK", result.explanation, {"step": counters["steps"]}),
                    )
                phase_id = result.phase_id
                self._emit(
                    "step.decision",
                    {
                        "step": counters["steps"],
                        "sim_time": float(sim_time),
                        "phase_id": phase_id,
                        "source": result.source,
                        "explanation": result.explanation,
                        "mp_phase_id": result.mp_phase_id,
                        "matches_mp": None if result.mp_phase_id is None else phase_id == result.mp_phase_id,
                        "tool_calls": result.tool_calls,
                        "llm_latency_ms": result.llm_latency_ms,
                        "decision_latency_ms": round((perf_counter() - step_started) * 1000, 3),
                        "override": None
                        if override is None
                        else {"user_id": override["user_id"], "remaining_steps": override["remaining_steps"]},
                    },
                )
                _, terminated, truncated, info = env.step(phase_id)
                self.controller.after_step(phase_id)
                if cfg.after_step_hook is not None:
                    try:
                        cfg.after_step_hook(
                            env._find_sumo_connection() if hasattr(env, "_find_sumo_connection") else None
                        )
                    except Exception:
                        logger.exception("after_step_hook failed")
                sim_time = float(info["step_time"])
                counters["steps"] += 1
                done = terminated or truncated
                reason = info.get("termination_reason")
        except Exception as exc:
            logger.exception("Simulation run {} failed", cfg.run_id)
            status, error = "failed", f"{type(exc).__name__}: {exc}"
        finally:
            if env is not None:
                try:
                    env.close()
                except Exception:
                    logger.exception("env.close failed")
        metrics: dict = {}
        if status != "failed":
            try:
                metrics = summarize_tripinfo(tripinfo, cfg.event_config_path)
            except Exception:
                logger.exception("tripinfo summary failed")
        summary = RunSummary(
            run_id=cfg.run_id,
            status=status,
            final_sim_time=sim_time,
            steps=counters["steps"],
            llm_decisions=counters["llm"],
            fallbacks=counters["fallbacks"],
            overrides=counters["overrides"],
            tripinfo_path=tripinfo,
            error=error,
            termination_reason=reason,
            metrics=metrics,
        )
        self._emit("run.status", {"status": status, "error": error})
        self._emit("run.summary", summary.to_dict())
        return summary
