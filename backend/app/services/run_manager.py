"""RunManager: one active simulation at a time, in a worker thread; persists and broadcasts its events."""

from __future__ import annotations

import asyncio
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from collections.abc import Callable

from loguru import logger
from sqlalchemy.orm import Session, sessionmaker

from backend.app.config import Settings
from backend.app.errors import ApiError
from backend.app.models import Camera, LLMProfile, Run, RunStep, User
from backend.app.schemas import RunCreate
from backend.app.security import SecretBox
from backend.app.services.camera_service import CameraService
from la_light.service.config import FINAL_STATUSES, LLMSettings, RunConfig
from la_light.service.messages import message

QUEUE_SIZE = 2000


@dataclass
class ActiveRun:
    run_id: str
    session: Any
    thread: threading.Thread | None = None
    static: dict | None = None
    status: dict | None = None
    pending_state: dict | None = None
    steps: int = 0


def resolve_event_config(scenarios_dir: str, scenario: str, event_config: str) -> Path:
    """Accept 'scenarios/4way/events/x.yaml', 'x.yaml' or 'x'; must stay inside scenarios/<scenario>/events."""
    events_dir = (Path(scenarios_dir) / scenario / "events").resolve()
    name = Path(event_config.replace("\\", "/")).name
    if not name.endswith((".yaml", ".yml")):
        name += ".yaml"
    path = (events_dir / name).resolve()
    if path.parent != events_dir or not path.exists():
        raise ApiError(400, "EVENT_CONFIG_NOT_FOUND", f"Event config {event_config!r} not found for {scenario}")
    return path


def display_path(path: Path, scenarios_dir: str) -> str:
    """'scenarios/<scenario>/events/<file>' regardless of where SCENARIOS_DIR lives."""
    try:
        return "scenarios/" + path.resolve().relative_to(Path(scenarios_dir).resolve()).as_posix()
    except ValueError:
        return str(path)


class RunManager:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker,
        secrets: SecretBox,
        camera_service: CameraService,
        session_builder: Callable[[RunConfig, Callable[[dict], None]], Any] | None = None,
    ) -> None:
        self.settings = settings
        self.session_factory = session_factory
        self.secrets = secrets
        self.cameras = camera_service
        self.session_builder = session_builder
        self.loop: asyncio.AbstractEventLoop | None = None
        self.active: ActiveRun | None = None
        self.subscribers: dict[str, set[asyncio.Queue]] = {}
        self._lock = threading.RLock()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    # ---- queries --------------------------------------------------------------
    @property
    def active_run_id(self) -> str | None:
        with self._lock:
            if self.active and self.active.thread and self.active.thread.is_alive():
                return self.active.run_id
            return None

    def _require_active(self, run_id: str) -> ActiveRun:
        with self._lock:
            active = self.active
        if active is None or active.run_id != run_id or not (active.thread and active.thread.is_alive()):
            raise ApiError(409, "RUN_NOT_ACTIVE", f"Run {run_id} is not running")
        return active

    # ---- start ----------------------------------------------------------------
    def start(self, db: Session, payload: RunCreate, user: User) -> Run:
        if self.active_run_id:
            raise ApiError(
                409, "RUN_ALREADY_ACTIVE", "Another run is active; stop it first", {"active_run_id": self.active_run_id}
            )
        event_path = resolve_event_config(self.settings.scenarios_dir, payload.scenario, payload.event_config)
        llm = None
        if payload.controller == "llm":
            profile = db.get(LLMProfile, payload.llm_profile_id) if payload.llm_profile_id else None
            if profile is None:
                if self.settings.sim_mode != "mock":
                    raise ApiError(400, "LLM_PROFILE_REQUIRED", "controller 'llm' needs an existing llm_profile_id")
                llm = LLMSettings(api_key="mock", model="mock", base_url="mock")
            else:
                llm = LLMSettings(
                    api_key=self.secrets.decrypt(profile.api_key_encrypted),
                    model=profile.model,
                    base_url=profile.base_url,
                    temperature=profile.temperature,
                    max_iterations=profile.max_iterations,
                    max_tool_rounds=profile.max_tool_rounds,
                    extra_body=dict(profile.extra_body or {}),
                )
        provider, hook, camera = None, None, None
        if payload.camera_id:
            camera = db.get(Camera, payload.camera_id)
            if camera is None:
                raise ApiError(404, "CAMERA_NOT_FOUND", f"Camera {payload.camera_id} not found")
            if camera.scenario != payload.scenario:
                raise ApiError(
                    400, "CAMERA_SCENARIO_MISMATCH", f"Camera ROIs are for {camera.scenario}, run is {payload.scenario}"
                )
            if camera.source_type == "sumo_screenshot":
                if self.settings.sim_mode != "real" or not payload.use_gui:
                    raise ApiError(
                        400, "SUMO_GUI_REQUIRED", "sumo_screenshot cameras need SIM_MODE=real and use_gui=true"
                    )
            pipeline = self.cameras.start(camera)
            provider = pipeline.latest_observation
            if camera.source_type == "sumo_screenshot":
                hook = pipeline.source.capture  # type: ignore[attr-defined]
        if payload.observation_source != "detector" and provider is None:
            raise ApiError(400, "CAMERA_REQUIRED", f"observation_source {payload.observation_source!r} needs camera_id")

        run = Run(
            scenario=payload.scenario,
            event_config=display_path(event_path, self.settings.scenarios_dir),
            controller=payload.controller,
            observation_source=payload.observation_source,
            llm_profile_id=payload.llm_profile_id if payload.controller == "llm" else None,
            camera_id=payload.camera_id,
            num_seconds=payload.num_seconds,
            use_gui=payload.use_gui,
            sim_mode=self.settings.sim_mode,
            status="queued",
            created_by=user.id,
        )
        db.add(run)
        db.commit()
        db.refresh(run)

        config = RunConfig(
            run_id=run.id,
            scenario=payload.scenario,
            event_config_path=str(event_path),
            controller=payload.controller,
            observation_source=payload.observation_source,
            llm=llm,
            num_seconds=payload.num_seconds,
            use_gui=payload.use_gui,
            output_dir=self.settings.results_dir,
            fixtime_green_seconds=payload.fixtime_green_seconds,
            camera_observation_provider=provider,
            after_step_hook=hook,
        )
        active = ActiveRun(run_id=run.id, session=None)
        on_event = lambda msg: self._on_event(active, msg)  # noqa: E731
        try:
            active.session = self._build_session(config, on_event)
        except ValueError as exc:
            self._finalize(run.id, "failed", str(exc))
            raise ApiError(400, "INVALID_RUN_CONFIG", str(exc)) from exc
        active.thread = threading.Thread(target=self._run_thread, args=(active,), name=f"run-{run.id}", daemon=True)
        with self._lock:
            self.active = active
        self._broadcast(message("run.status", run.id, {"status": "queued", "error": None}))
        active.thread.start()
        return run

    def _build_session(self, config: RunConfig, on_event: Callable[[dict], None]) -> Any:
        if self.session_builder:
            return self.session_builder(config, on_event)
        if self.settings.sim_mode == "mock":
            from la_light.service.mock_session import MockSession

            return MockSession(config, on_event, step_seconds=self.settings.mock_step_seconds)
        from la_light.service.session import SimulationSession

        return SimulationSession(config, on_event)

    def _run_thread(self, active: ActiveRun) -> None:
        try:
            active.session.run()
        except Exception as exc:  # sessions report their own failures; this is a last resort
            logger.exception("Run {} crashed", active.run_id)
            self._finalize(active.run_id, "failed", f"{type(exc).__name__}: {exc}")
            self._broadcast(message("run.status", active.run_id, {"status": "failed", "error": str(exc)}))

    # ---- events from the simulation thread ------------------------------------
    def _on_event(self, active: ActiveRun, msg: dict) -> None:
        try:
            self._persist(active, msg)
        except Exception:
            logger.exception("Persisting {} for {} failed", msg.get("type"), active.run_id)
        self._broadcast(msg)

    def _persist(self, active: ActiveRun, msg: dict) -> None:
        kind, data = msg["type"], msg["data"]
        if kind == "step.state":
            active.pending_state = data
            return
        with self.session_factory() as db:
            run = db.get(Run, active.run_id)
            if run is None:
                return
            if kind == "run.static":
                active.static = data
                run.static_info = data
            elif kind == "run.status":
                active.status = data
                if data["status"] == "running" and run.started_at is None:
                    run.started_at = datetime.now(timezone.utc)
                if data["status"] in FINAL_STATUSES:
                    run.finished_at = datetime.now(timezone.utc)
                    run.error = data.get("error")
                run.status = data["status"]
            elif kind == "step.decision":
                db.add(
                    RunStep(
                        run_id=active.run_id,
                        step=data["step"],
                        sim_time=data["sim_time"],
                        phase_id=data["phase_id"],
                        source=data["source"],
                        explanation=data["explanation"],
                        mp_phase_id=data.get("mp_phase_id"),
                        state=active.pending_state,
                        decision=data,
                    )
                )
                active.pending_state = None
                active.steps = data["step"] + 1
                run.steps = active.steps
            elif kind == "run.summary":
                run.summary = data
                run.final_sim_time = data.get("final_sim_time")
                run.steps = data.get("steps", run.steps)
                run.status = data.get("status", run.status)
                run.error = data.get("error")
            else:
                return
            db.commit()

    def _finalize(self, run_id: str, status: str, error: str | None) -> None:
        with self.session_factory() as db:
            run = db.get(Run, run_id)
            if run:
                run.status, run.error, run.finished_at = status, error, datetime.now(timezone.utc)
                db.commit()

    # ---- broadcast ---------------------------------------------------------------
    def _broadcast(self, msg: dict) -> None:
        if self.loop is None or self.loop.is_closed():
            return
        try:
            self.loop.call_soon_threadsafe(self._fanout, msg)
        except RuntimeError:  # loop closed during shutdown
            pass

    def _fanout(self, msg: dict) -> None:
        for queue in list(self.subscribers.get(msg["run_id"], ())):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            queue.put_nowait(msg)

    def subscribe(self, run_id: str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        self.subscribers.setdefault(run_id, set()).add(queue)
        return queue

    def unsubscribe(self, run_id: str, queue: asyncio.Queue) -> None:
        queues = self.subscribers.get(run_id)
        if queues:
            queues.discard(queue)
            if not queues:
                self.subscribers.pop(run_id, None)

    def initial_messages(self, run: Run) -> list[dict]:
        """Sent to a WebSocket client right after it connects (status, static, latest step)."""
        msgs = [message("run.status", run.id, {"status": run.status, "error": run.error})]
        if run.static_info:
            msgs.append(message("run.static", run.id, run.static_info))
        with self.session_factory() as db:
            last = db.query(RunStep).filter(RunStep.run_id == run.id).order_by(RunStep.step.desc()).first()
            if last is not None:
                if last.state:
                    msgs.append(message("step.state", run.id, last.state))
                msgs.append(message("step.decision", run.id, last.decision))
        if run.summary and run.status in FINAL_STATUSES:
            msgs.append(message("run.summary", run.id, run.summary))
        return msgs

    # ---- controls ----------------------------------------------------------------
    def pause(self, run_id: str) -> None:
        self._require_active(run_id).session.pause()

    def resume(self, run_id: str) -> None:
        self._require_active(run_id).session.resume()

    def stop(self, run_id: str) -> None:
        self._require_active(run_id).session.stop()

    def override(self, run_id: str, phase_id: int, hold_steps: int, user_id: str) -> None:
        active = self._require_active(run_id)
        phase_count = (active.static or {}).get("phase_count")
        if phase_count is not None and phase_id >= phase_count:
            raise ApiError(400, "INVALID_PHASE", f"phase_id must be < {phase_count}")
        active.session.override_phase(phase_id, hold_steps, user_id)
        self._broadcast(
            message(
                "event.alert",
                run_id,
                {
                    "level": "info",
                    "code": "OVERRIDE",
                    "message": f"Phase {phase_id} forced for {hold_steps} step(s)",
                    "details": {"user_id": user_id, "phase_id": phase_id, "hold_steps": hold_steps},
                },
            )
        )

    def clear_override(self, run_id: str) -> None:
        self._require_active(run_id).session.clear_override()

    def shutdown(self, timeout: float = 10.0) -> None:
        with self._lock:
            active = self.active
        if active and active.thread and active.thread.is_alive():
            active.session.stop()
            active.thread.join(timeout=timeout)

    def recover_orphans(self) -> None:
        """Runs left 'running' by a previous process can never finish: mark them failed."""
        with self.session_factory() as db:
            for run in db.query(Run).filter(Run.status.not_in(FINAL_STATUSES)).all():
                run.status, run.error = "failed", "Server restarted while the run was active"
                run.finished_at = datetime.now(timezone.utc)
            db.commit()
