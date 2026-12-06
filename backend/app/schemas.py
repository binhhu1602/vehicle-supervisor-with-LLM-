"""Pydantic request/response models. contracts/openapi.json is generated from these."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "operator", "viewer"]
Scenario = Literal["3way", "4way"]
ControllerType = Literal["llm", "maxpressure", "fixtime", "manual"]
ObservationSource = Literal["detector", "camera", "fused"]
RunStatus = Literal["queued", "running", "paused", "stopping", "finished", "stopped", "failed"]
SourceType = Literal["video_file", "rtsp", "sumo_screenshot", "mock"]
MOVEMENT_RE = re.compile(r"^-?[A-Za-z0-9_]+--[lsr]$")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] = {}


class ErrorResponse(BaseModel):
    error: ErrorDetail


# ---- auth / users ---------------------------------------------------------------
class UserOut(ORM):
    id: str
    username: str
    role: Role
    is_active: bool
    created_at: datetime


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserOut


class UserCreate(BaseModel):
    username: Annotated[str, Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")]
    password: Annotated[str, Field(min_length=6, max_length=128)]
    role: Role = "viewer"


class UserUpdate(BaseModel):
    password: Annotated[str, Field(min_length=6, max_length=128)] | None = None
    role: Role | None = None
    is_active: bool | None = None


# ---- LLM profiles -----------------------------------------------------------------
class LLMProfileBase(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    model: Annotated[str, Field(min_length=1, max_length=100)]
    base_url: Annotated[str, Field(min_length=1, max_length=255)] = "https://api.openai.com/v1"
    temperature: Annotated[float, Field(ge=0, le=2)] = 0.0
    max_iterations: Annotated[int, Field(ge=1, le=20)] = 8
    max_tool_rounds: Annotated[int, Field(ge=0, le=10)] = 2
    extra_body: dict[str, Any] = {}


class LLMProfileCreate(LLMProfileBase):
    api_key: Annotated[str, Field(min_length=1)]


class LLMProfileUpdate(BaseModel):
    name: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    temperature: Annotated[float, Field(ge=0, le=2)] | None = None
    max_iterations: Annotated[int, Field(ge=1, le=20)] | None = None
    max_tool_rounds: Annotated[int, Field(ge=0, le=10)] | None = None
    extra_body: dict[str, Any] | None = None


class LLMProfileOut(ORM, LLMProfileBase):
    id: str
    api_key_hint: str
    created_at: datetime


class LLMTestResult(BaseModel):
    ok: bool
    latency_ms: float
    message: str


# ---- cameras --------------------------------------------------------------------
Point = Annotated[list[Annotated[float, Field(ge=0, le=1)]], Field(min_length=2, max_length=2)]


class RoiIn(BaseModel):
    movement_id: str
    polygon: Annotated[list[Point], Field(min_length=3, max_length=50)]

    @field_validator("movement_id")
    @classmethod
    def _movement(cls, value: str) -> str:
        if not MOVEMENT_RE.match(value):
            raise ValueError("movement_id must look like 'E0--s' or '-E1--l'")
        return value


class RoiOut(ORM):
    movement_id: str
    polygon: list[list[float]]


class CameraBase(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    source_type: SourceType
    uri: Annotated[str, Field(max_length=500)] = ""
    scenario: Scenario = "4way"
    detector: Literal["mock", "custom"] = "mock"
    detector_options: dict[str, Any] = {}
    target_fps: Annotated[float, Field(gt=0, le=30)] = 5.0
    confidence: Annotated[float, Field(ge=0, le=1)] = 0.35
    anchor: Literal["bottom_center", "center"] = "bottom_center"


class CameraCreate(CameraBase):
    rois: list[RoiIn] | None = Field(None, description="None = default ROIs for mock cameras, [] = no ROIs")


class CameraUpdate(BaseModel):
    name: str | None = None
    source_type: SourceType | None = None
    uri: str | None = None
    scenario: Scenario | None = None
    detector: Literal["mock", "custom"] | None = None
    detector_options: dict[str, Any] | None = None
    target_fps: Annotated[float, Field(gt=0, le=30)] | None = None
    confidence: Annotated[float, Field(ge=0, le=1)] | None = None
    anchor: Literal["bottom_center", "center"] | None = None
    rois: list[RoiIn] | None = None


class CameraOut(ORM, CameraBase):
    id: str
    rois: list[RoiOut]
    created_at: datetime
    preview_running: bool = False


class CameraObservation(BaseModel):
    camera_id: str | None = None
    captured_at: str | None = None
    status: Literal["ok", "degraded", "offline"]
    fps: float | None = None
    total_detections: int | None = None
    error: str | None = None
    movements: dict[str, dict[str, Any]]


# ---- locations (map) -------------------------------------------------------------
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class LocationBase(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    address: Annotated[str, Field(max_length=255)] = ""
    description: Annotated[str, Field(max_length=2000)] = ""
    latitude: Latitude
    longitude: Longitude
    scenario: Scenario = "4way"
    camera_id: str | None = None


class LocationCreate(LocationBase):
    pass


class LocationUpdate(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100)] | None = None
    address: Annotated[str, Field(max_length=255)] | None = None
    description: Annotated[str, Field(max_length=2000)] | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    scenario: Scenario | None = None
    camera_id: str | None = Field(None, description='Omit to keep, null or "" to unlink the camera')


class LocationOut(ORM, LocationBase):
    id: str
    created_at: datetime
    camera_name: str | None = None
    camera_running: bool = Field(False, description="The linked camera pipeline is producing frames")
    active_run_id: str | None = Field(None, description="The active run uses this location's camera")
    active_run_status: RunStatus | None = None


# ---- scenarios / events ---------------------------------------------------------------
class EventFileInfo(BaseModel):
    name: str
    path: str
    accidents: int
    special_vehicles: int
    sensor_failures: int


class ScenarioOut(BaseModel):
    name: Scenario
    movements: list[str]
    phase_movements: dict[str, list[str]]
    edges: list[str]
    event_configs: list[EventFileInfo]


class SpecialVehicleIn(BaseModel):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+$")]
    vehicle_type: Literal["ambulance", "rescue", "police", "fire"] = "ambulance"
    depart_time: Annotated[float, Field(ge=0)]
    route: Annotated[list[str], Field(min_length=2)]
    priority: Annotated[int, Field(ge=1, le=5)] = 1


class AccidentIn(BaseModel):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+$")]
    depart_time: Annotated[float, Field(ge=0)]
    edge_id: str
    lane_index: Annotated[int, Field(ge=0)] = 0
    position: Annotated[float, Field(ge=0)]
    type: Literal["parked_car", "barrier"] = "parked_car"
    duration: Annotated[float, Field(gt=0)] = 60


class SensorFailureIn(BaseModel):
    id: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+$")]
    depart_time: Annotated[float, Field(ge=0)]
    detector_id: str
    duration: Annotated[float, Field(gt=0)] = 60


class EventConfigCreate(BaseModel):
    name: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
    special_vehicles: list[SpecialVehicleIn] = []
    accidents: list[AccidentIn] = []
    sensor_failures: list[SensorFailureIn] = []


class EventConfigDetail(BaseModel):
    name: str
    path: str
    content: dict[str, Any]
    yaml: str


# ---- runs ---------------------------------------------------------------------
class RunCreate(BaseModel):
    scenario: Scenario
    event_config: str = Field(description="Path like scenarios/4way/events/special_vehicles.yaml")
    controller: ControllerType
    observation_source: ObservationSource = "detector"
    llm_profile_id: str | None = None
    camera_id: str | None = None
    num_seconds: Annotated[int, Field(gt=0, le=36000)] | None = None
    use_gui: bool = False
    fixtime_green_seconds: Annotated[int, Field(ge=4, le=3599)] = 20


class RunOut(ORM):
    id: str
    scenario: Scenario
    event_config: str
    controller: ControllerType
    observation_source: ObservationSource
    llm_profile_id: str | None
    camera_id: str | None
    num_seconds: int | None
    use_gui: bool
    sim_mode: Literal["mock", "real"]
    status: RunStatus
    created_by: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    final_sim_time: float | None
    steps: int
    summary: dict[str, Any] | None
    error: str | None


class RunDetail(RunOut):
    static_info: dict[str, Any] | None


class RunList(BaseModel):
    items: list[RunOut]
    total: int


class OverrideRequest(BaseModel):
    phase_id: Annotated[int, Field(ge=0)]
    hold_steps: Annotated[int, Field(ge=1, le=100)] = 3


class OverrideLogOut(ORM):
    id: int
    user_id: str
    phase_id: int | None
    hold_steps: int
    created_at: datetime


class StepOut(ORM):
    step: int
    sim_time: float
    phase_id: int
    source: str
    explanation: str
    mp_phase_id: int | None
    state: dict[str, Any] | None
    decision: dict[str, Any]


class StepList(BaseModel):
    items: list[StepOut]
    total: int


class CompareRow(BaseModel):
    run_id: str
    scenario: str
    controller: str
    observation_source: str
    sim_mode: str
    status: str
    steps: int
    llm_decisions: int | None
    fallbacks: int | None
    overrides: int | None
    vehicles: int | None
    completion_rate: float | None
    regular_travel_time: float | None
    regular_waiting_time: float | None
    special_travel_time: float | None
    special_waiting_time: float | None
    llm_match_mp_rate: float | None


class CompareResult(BaseModel):
    rows: list[CompareRow]


class Health(BaseModel):
    status: Literal["ok"]
    version: str
    sim_mode: Literal["mock", "real"]
    active_run_id: str | None
