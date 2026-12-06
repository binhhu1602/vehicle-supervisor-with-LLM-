"""Expose camera observations to the LLM agent (observation_source camera / fused)."""

from __future__ import annotations

from copy import deepcopy
from collections.abc import Callable

from la_light.llm.memory import EpisodeMemory
from la_light.llm.protocol import tool
from la_light.llm.tools import TSCToolsAdapter, TrafficStateProvider
from la_light.service.messages import camera_occupancy, max_pressure, mp_phase_movements

CAMERA_PROMPT = {
    "camera": """
Camera mode: snapshot.occupancy comes from the roadside camera (vehicle boxes inside
lane regions, percent), not from loop detectors. snapshot.camera.status 'offline'
or a null reading means unknown demand, never zero demand. expert_advice is
computed from the same camera occupancy. get_camera_observation returns counts per
movement and vehicle classes.
""",
    "fused": """
Fused mode: snapshot.occupancy comes from loop detectors and snapshot.camera holds
the roadside camera estimate (vehicle counts and occupancy per movement). When a
detector reading is null, use the camera estimate for that movement. If the two
sources disagree strongly, say which one you trust. Camera status 'offline' means
the camera adds no information. get_camera_observation returns the full camera view.
""",
}


class CameraAwareToolsAdapter(TSCToolsAdapter):
    """TSCToolsAdapter plus a camera snapshot field and a `get_camera_observation` tool."""

    def __init__(
        self,
        env: TrafficStateProvider,
        memory: EpisodeMemory,
        camera_provider: Callable[[], dict | None],
        observation_source: str,
    ):
        super().__init__(env, memory)
        if observation_source not in ("camera", "fused"):
            raise ValueError("CameraAwareToolsAdapter needs observation_source camera or fused")
        self.camera_provider = camera_provider
        self.observation_source = observation_source

    def _camera(self) -> dict | None:
        if "camera" not in self.cache:
            try:
                self.cache["camera"] = deepcopy(self.camera_provider())
            except Exception as exc:  # a broken camera must not break the decision
                self.cache["camera"] = {"status": "offline", "error": str(exc), "movements": {}}
        return self.cache["camera"]

    def get_traffic_snapshot(self) -> dict:
        if self.sim_time is None:
            raise RuntimeError("Call begin_decision before querying traffic tools")
        if "snapshot" in self.cache:
            return deepcopy(self.cache["snapshot"])
        snapshot = super().get_traffic_snapshot()
        camera = self._camera()
        compact = (
            None
            if camera is None
            else {
                "status": camera.get("status", "offline"),
                "captured_at": camera.get("captured_at"),
                "movements": {
                    m: {"vehicle_count": v.get("vehicle_count"), "occupancy_est": v.get("occupancy_est")}
                    for m, v in camera.get("movements", {}).items()
                },
            }
        )
        snapshot["camera"] = compact
        if self.observation_source == "camera":
            occupancy = camera_occupancy(camera)
            snapshot["occupancy"] = {movement: occupancy.get(movement) for movement in snapshot["occupancy"]}
            snapshot["occupancy_source"] = "camera"
            snapshot["expert_advice"] = {"method": "MP", **self._get_phase_recommendation()}
        else:
            snapshot["occupancy_source"] = "detector"
        self.cache["snapshot"] = snapshot
        return deepcopy(snapshot)

    def _get_phase_recommendation(self) -> dict:
        if self.observation_source != "camera":
            return super()._get_phase_recommendation()
        if "recommendation" not in self.cache:
            phase_movements = mp_phase_movements(self.env)
            best, scores = max_pressure(phase_movements, camera_occupancy(self._camera()))
            self.cache["recommendation"] = {
                "phase_scores": {f"Phase-{phase}": score for phase, score in scores.items()},
                "recommended_phase": f"Phase-{best}",
                "recommended_movements": phase_movements.get(str(best), []),
                "occupancy_source": "camera",
            }
        return self.cache["recommendation"]

    @tool(
        description=(
            "No arguments. Read the latest roadside camera observation: status, vehicle count, "
            "estimated occupancy and vehicle classes per movement. Offline or missing readings "
            "mean unknown demand."
        )
    )
    def get_camera_observation(self) -> dict:
        snapshot = self.get_traffic_snapshot()
        return {"sim_time": snapshot["sim_time"], "camera": deepcopy(self._camera())}
