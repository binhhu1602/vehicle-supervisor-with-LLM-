"""Configuration and result objects shared by real and mock sessions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal
from collections.abc import Callable

ControllerType = Literal["llm", "maxpressure", "fixtime", "manual"]
ObservationSource = Literal["detector", "camera", "fused"]
RunStatus = Literal["queued", "running", "paused", "stopping", "finished", "stopped", "failed"]
FINAL_STATUSES = ("finished", "stopped", "failed")


@dataclass
class LLMSettings:
    api_key: str
    model: str
    base_url: str
    temperature: float = 0.0
    max_iterations: int = 8
    max_tool_rounds: int = 2
    extra_body: dict = field(default_factory=dict)
    proxy: str | None = None
    timeout_seconds: float = 60.0


@dataclass
class RunConfig:
    run_id: str
    scenario: Literal["3way", "4way"]
    event_config_path: str
    controller: ControllerType
    observation_source: ObservationSource = "detector"
    llm: LLMSettings | None = None
    num_seconds: int | None = None
    use_gui: bool = False
    output_dir: str = "results"
    tls_id: str = "J1"
    fixtime_green_seconds: int = 20
    # Returns the latest CameraObservation dict (README_DOAN.md 5.4) or None.
    camera_observation_provider: Callable[[], dict | None] | None = None
    # Called in the simulation thread after every env.step with the TraCI connection,
    # e.g. to take a SUMO-GUI screenshot for a `sumo_screenshot` camera.
    after_step_hook: Callable[[Any], None] | None = None

    def validate(self) -> None:
        if self.scenario not in ("3way", "4way"):
            raise ValueError(f"Unknown scenario {self.scenario!r}")
        if self.controller not in ("llm", "maxpressure", "fixtime", "manual"):
            raise ValueError(f"Unknown controller {self.controller!r}")
        if self.observation_source not in ("detector", "camera", "fused"):
            raise ValueError(f"Unknown observation source {self.observation_source!r}")
        if self.controller == "llm" and self.llm is None:
            raise ValueError("controller 'llm' requires llm settings")
        if self.observation_source != "detector" and self.camera_observation_provider is None:
            raise ValueError(f"observation_source {self.observation_source!r} requires a camera")
        if self.num_seconds is not None and self.num_seconds <= 0:
            raise ValueError("num_seconds must be positive")
        if not 4 <= self.fixtime_green_seconds < 3600:
            raise ValueError("fixtime_green_seconds must be between 4 and 3599")


@dataclass
class RunSummary:
    run_id: str
    status: Literal["finished", "stopped", "failed"]
    final_sim_time: float
    steps: int
    llm_decisions: int
    fallbacks: int
    overrides: int
    tripinfo_path: str | None
    error: str | None = None
    termination_reason: str | None = None
    metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)
