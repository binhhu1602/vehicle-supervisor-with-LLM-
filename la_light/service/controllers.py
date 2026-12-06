"""Signal controllers used by SimulationSession.

Each controller picks the next green phase for one decision step. The LLM controller
follows the same decision procedure as run_llm_tsc.py (agent, reformat retry, MP fallback).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from collections.abc import Callable

from la_light.llm.decision import get_traditional_fallback_phase, parse_agent_response
from la_light.runtime import parse_phase_id
from la_light.service.config import LLMSettings, RunConfig
from la_light.service.messages import camera_occupancy, max_pressure, mp_phase_movements


@dataclass
class DecisionContext:
    env: Any
    step: int
    sim_time: float
    previous_phase_id: int
    phase_num: int
    camera: dict | None = None


@dataclass
class DecisionResult:
    phase_id: int
    source: str
    explanation: str
    mp_phase_id: int | None = None
    tool_calls: list[dict] = field(default_factory=list)
    api_calls: list[dict] = field(default_factory=list)
    llm_error: str | None = None

    @property
    def llm_latency_ms(self) -> float:
        return round(sum(call.get("latency_ms", 0.0) for call in self.api_calls), 3)


def mp_phase(env: Any, phase_num: int, observation_source: str = "detector", camera: dict | None = None) -> int | None:
    """Max-Pressure phase from detectors, or from the camera in camera mode."""
    if observation_source == "camera":
        best, _ = max_pressure(mp_phase_movements(env), camera_occupancy(camera))
        return best % phase_num
    recommended = parse_phase_id(env.get_traditional_decision().get("recommended_phase"))
    return None if recommended is None else recommended % phase_num


class Controller:
    name = "base"
    delta_time = 5

    def setup(self, env: Any) -> None:  # called once after env.reset()
        pass

    def decide(self, ctx: DecisionContext) -> DecisionResult:
        raise NotImplementedError

    def after_step(self, phase_id: int) -> None:
        pass


class MaxPressureController(Controller):
    name = "maxpressure"

    def __init__(self, observation_source: str = "detector"):
        self.observation_source = observation_source

    def decide(self, ctx: DecisionContext) -> DecisionResult:
        recommended = mp_phase(ctx.env, ctx.phase_num, self.observation_source, ctx.camera)
        phase_id = ctx.previous_phase_id if recommended is None else recommended
        source = "camera" if self.observation_source == "camera" else "detector"
        return DecisionResult(
            phase_id=phase_id,
            source="maxpressure",
            mp_phase_id=recommended,
            explanation=f"Max-Pressure: highest summed {source} occupancy.",
        )


class FixTimeController(Controller):
    name = "fixtime"

    def __init__(self, green_seconds: int = 20):
        self.delta_time = green_seconds
        self._next = 0

    def setup(self, env: Any) -> None:
        self._next = 0

    def decide(self, ctx: DecisionContext) -> DecisionResult:
        phase_id = self._next % ctx.phase_num
        self._next = phase_id + 1
        return DecisionResult(
            phase_id=phase_id, source="fixtime", explanation=f"Fixed cycle, {self.delta_time}s green per phase."
        )


class ManualController(Controller):
    """Keeps the current phase; the operator changes it with SimulationSession.override_phase."""

    name = "manual"

    def decide(self, ctx: DecisionContext) -> DecisionResult:
        return DecisionResult(
            phase_id=ctx.previous_phase_id,
            source="manual",
            explanation="Manual mode: holding phase until the operator changes it.",
        )


class LLMController(Controller):
    name = "llm"

    def __init__(
        self,
        settings: LLMSettings,
        observation_source: str = "detector",
        camera_provider: Callable[[], dict | None] | None = None,
        client_factory: Callable[[LLMSettings], Any] | None = None,
    ):
        self.settings = settings
        self.observation_source = observation_source
        self.camera_provider = camera_provider
        self.client_factory = client_factory or _openai_client
        self.adapter: Any = None
        self.memory: Any = None
        self.agent: Any = None

    def setup(self, env: Any) -> None:
        from la_light.llm.agent import SimplifiedReActAgent
        from la_light.llm.memory import EpisodeMemory
        from la_light.llm.prompts import PromptManager
        from la_light.llm.protocol import ToolRegistry
        from la_light.llm.tools import TSCToolsAdapter

        self.memory = EpisodeMemory()
        if self.observation_source == "detector":
            self.adapter = TSCToolsAdapter(env, self.memory)
            extra_prompt = ""
        else:
            from la_light.service.camera_provider import CAMERA_PROMPT, CameraAwareToolsAdapter

            self.adapter = CameraAwareToolsAdapter(env, self.memory, self.camera_provider, self.observation_source)
            extra_prompt = CAMERA_PROMPT[self.observation_source]
        self.adapter.reset_episode()
        tools = ToolRegistry().register_from_object(self.adapter)
        self.agent = SimplifiedReActAgent(
            llm_client=self.client_factory(self.settings),
            tools_dict=tools,
            system_prompt=PromptManager.get_system_prompt(self.memory.render_static_context()) + extra_prompt,
            max_iterations=self.settings.max_iterations,
            model=self.settings.model,
            temperature=self.settings.temperature,
            verbose=False,
            max_tool_rounds=self.settings.max_tool_rounds,
            extra_body=self.settings.extra_body,
        )

    def decide(self, ctx: DecisionContext) -> DecisionResult:
        from la_light.llm.prompts import PromptManager

        snapshot = self.adapter.begin_decision(ctx.sim_time)
        api_calls: list[dict] = []
        tool_calls: list[dict] = []
        response = self.agent.run(
            PromptManager.get_agent_message(
                sim_step=ctx.sim_time, last_step_action=ctx.previous_phase_id, snapshot=snapshot
            ),
            reset_history=True,
        )
        api_calls += self.agent.last_run_stats["api_calls"]
        tool_calls += self.agent.last_run_stats["tool_calls"]
        parsed = parse_agent_response(response)
        if not parsed["has_valid_decision"] or not 0 <= parsed["phase_id"] < ctx.phase_num:
            response = self.agent.run(PromptManager.get_error_handling_prompt(), reset_history=False, allow_tools=False)
            api_calls += self.agent.last_run_stats["api_calls"]
            tool_calls += self.agent.last_run_stats["tool_calls"]
            parsed = parse_agent_response(response)

        recommendation = self.adapter.get_phase_recommendation()["recommendation"]
        mp_phase_id = parse_phase_id(recommendation.get("recommended_phase"))
        api_error = next((call["error"] for call in api_calls if "error" in call), None)
        if parsed["has_valid_decision"] and 0 <= parsed["phase_id"] < ctx.phase_num:
            phase_id, source, explanation = parsed["phase_id"], "llm", str(parsed["explanation"])
        else:
            if self.observation_source == "camera":
                phase_id = mp_phase_id if mp_phase_id is not None else ctx.previous_phase_id
            else:
                phase_id = get_traditional_fallback_phase(ctx.env, ctx.previous_phase_id, ctx.phase_num)
            source = "traditional_fallback"
            explanation = (
                ("LLM unavailable, used Max-Pressure: " + api_error)
                if api_error
                else "LLM returned no valid phase; used Max-Pressure."
            )
        self.memory.remember(snapshot, phase_id)
        return DecisionResult(
            phase_id=phase_id,
            source=source,
            explanation=explanation,
            mp_phase_id=mp_phase_id,
            tool_calls=_compact_tool_calls(tool_calls),
            api_calls=api_calls,
            llm_error=api_error,
        )


def _compact_tool_calls(calls: list[dict]) -> list[dict]:
    return [
        {
            "name": call["name"],
            "arguments": call.get("arguments", {}),
            "success": bool(call.get("success")),
            "latency_ms": round(call.get("latency_ms", 0.0), 3),
        }
        for call in calls
    ]


def _openai_client(settings: LLMSettings) -> Any:
    import httpx
    from openai import OpenAI

    return OpenAI(
        api_key=settings.api_key,
        base_url=settings.base_url,
        timeout=settings.timeout_seconds,
        http_client=httpx.Client(proxy=settings.proxy, trust_env=False),
    )


def build_controller(config: RunConfig, client_factory: Callable[[LLMSettings], Any] | None = None) -> Controller:
    if config.controller == "llm":
        assert config.llm is not None
        return LLMController(config.llm, config.observation_source, config.camera_observation_provider, client_factory)
    if config.controller == "maxpressure":
        return MaxPressureController(config.observation_source)
    if config.controller == "fixtime":
        return FixTimeController(config.fixtime_green_seconds)
    return ManualController()
