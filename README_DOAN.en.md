# SmartLight Control Center - Software Engineering Course Project

**Language:** [Tiếng Việt](README_DOAN.md) | English

> **Traffic signal control software with camera and LLM integration.**
>
> This file is the single source of truth for the team and for every AI agent working in this repository. Every agent must read it before starting a task.
> The original README ([README.md](README.md)) describes the LA-Light research core. Do not edit that file.

**Status (2026-12-06):** the system runs end to end: backend, frontend, camera, LLM, real SUMO, and documentation. Remaining:
- **T30:** plug the team's trained vehicle detector into [vision/custom_detector.py](vision/custom_detector.py) (see section 6).
- **T46:** experiments with a real LLM (optional).

Details are in [project_docs/handoff/](project_docs/handoff/).

---

## Contents
1. [Product overview](#1-product-overview)
2. [Requirements](#2-requirements)
3. [Architecture](#3-architecture)
4. [Repository layout and ownership](#4-repository-layout-and-ownership)
5. [Contracts](#5-contracts)
6. [Agent roles](#6-agent-roles)
7. [Task board](#7-task-board)
8. [Multi-agent workflow](#8-multi-agent-workflow)
9. [Setup and running](#9-setup-and-running)
10. [Testing and Definition of Done](#10-testing-and-definition-of-done)
11. [Course deliverables](#11-course-deliverables)
12. [Risks and technical notes](#12-risks-and-technical-notes)

---

## 1. Product overview

### 1.1 Problem
Fixed-time signals and classic algorithms such as Max-Pressure handle unusual situations poorly: ambulances, accidents that block a lane, broken sensors. The **LA-Light** core in this repository lets an LLM act as a "traffic officer": it calls tools to observe the junction, then chooses the next signal phase and explains why. The core only has command-line scripts. It has no camera, no user interface and no management features.

### 1.2 Product
**SmartLight Control Center** is a web application for a traffic operations center:
- **Live monitoring** of one junction: signals, density per movement, priority vehicles, incidents, and the camera picture with detection boxes.
- **LLM control** with an explanation for every decision. If the LLM fails, the system falls back to Max-Pressure. Operators can **force a phase** when needed.
- **Camera-based vehicle counting**, fed to the LLM as an observation source. The detector can be replaced with the team's own model.
- **Scenarios** with accidents, priority vehicles and sensor failures, plus a **comparison** of LLM, Max-Pressure and fixed-time control.
- **Management** of users (three roles), cameras and ROI regions, LLM configurations, event scenarios and run history.

### 1.3 Scope

| In scope | Out of scope |
|---|---|
| One junction per run (`3way`, `4way`) | Coordinating several junctions |
| Decisions on SUMO simulation (`SIM_MODE=real`) or synthetic data (`mock`) | Connecting to real signal controllers |
| Cameras: video file, RTSP, SUMO-GUI screenshots, simulated camera | Installing cameras in the field |
| One active run at a time | Parallel sessions |
| Pluggable vehicle detector (`mock` or the team's model) | Training models inside the software |

---

## 2. Requirements
Full version (Vietnamese): [project_docs/SRS.md](project_docs/SRS.md).

**Actors:**
- Users: Admin, Operator, Viewer.
- External systems: LLM service, SUMO, Camera.

| ID | Use case | Actor |
|---|---|---|
| UC01 | Log in, log out | All |
| UC02 | Manage users and roles | Admin |
| UC03 | Manage LLM configurations, test the connection | Admin |
| UC04 | Manage cameras, draw ROIs, preview | Admin (preview: Operator) |
| UC05 | Manage event scenarios | Operator |
| UC06 | Create and start a run | Operator |
| UC07 | Pause, resume, stop a run | Operator |
| UC08 | Live monitoring | Viewer |
| UC09 | Manual override (force a phase for N steps) | Operator |
| UC10 | History and step-by-step replay | Viewer |
| UC11 | Compare runs, export CSV/JSON | Viewer |

Functional requirements FR01 to FR13 and non-functional requirements NFR01 to NFR08, each with its test cases, are in sections 4 and 5 of the SRS. The requirement that matters most for multi-agent work is **NFR01**: everything must run in mock mode, without SUMO, an LLM or a GPU.

---

## 3. Architecture
Full version (Vietnamese): [project_docs/architecture.md](project_docs/architecture.md). Diagrams: [project_docs/diagrams/](project_docs/diagrams/).

The system has four layers. Each layer calls the one below it.

| Layer | Folder | Role | Link to the layer above |
|---|---|---|---|
| 1. Web UI | `frontend/` | React 18, Vite, TypeScript, Tailwind. Pages: Login, Live monitoring, Map, Runs, Run detail and replay, Compare, Cameras and ROI, Scenarios, LLM configuration, Users | None |
| 2. Backend | `backend/app/` | FastAPI in one process: `api/`, `services/` (RunManager, CameraService, report), `models.py`, SQLite | REST `/api/*` (JWT); WebSocket `/ws/runs/{id}?token=`; MJPEG `/api/cameras/{id}/stream` |
| 3a. Control layer | `la_light/service/` | SimulationSession and MockSession; controllers llm, maxpressure, fixtime, manual; CameraAwareToolsAdapter (adds the `get_camera_observation` tool) | Runs in a worker thread started by RunManager |
| 3b. Camera | `vision/` | CameraPipeline: frame source, detector (mock or custom), ROI lane counter | One thread per camera; the control layer reads `latest_observation()` |
| 4. LA-Light core | `la_light/env`, `la_light/llm` | TransSimHub, SUMO and events; ReAct agent and tools. **Existing code, not modified** | Calls an OpenAI-compatible LLM API (GPT, DeepSeek, Gemini, Ollama...) |

### 3.1 Technology

| Layer | Technology |
|---|---|
| Simulation core | Python 3.10 or newer, SUMO (`eclipse-sumo` wheel), TransSimHub |
| Camera | OpenCV (headless), shapely; pluggable detector |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (WAL), python-jose (JWT), passlib/bcrypt, cryptography (Fernet), uvicorn |
| Frontend | React 18, Vite 5, TypeScript, TailwindCSS, React Router, TanStack Query, Recharts, `openapi-typescript` |
| Testing | pytest, pytest-cov, jsonschema, TestClient; Vitest, Testing Library; Playwright (manual e2e) |
| Code quality | ruff (`ruff.toml`), ESLint, `tsc` |
| Deployment | `Dockerfile` (one container serving the API and the built frontend), `docker-compose.yml`, GitHub Actions CI |

### 3.2 Design decisions
1. **The core is not modified.** `la_light/service` wraps the loop of `run_llm_tsc.py` and keeps its decision procedure: ask the agent; if the answer has the wrong format, ask once more; if it is still wrong, use Max-Pressure. The `run_*.py` scripts are unchanged.
2. **Mock first.** `MockSession`, `MockDetector` and the simulated camera use junction layouts taken from the real SUMO networks, so frontend and backend work can proceed without SUMO.
3. **OpenAPI is generated from code.** The chain is `backend/app/schemas.py`, then `contracts/openapi.json`, then `frontend/src/api/schema.d.ts`. CI checks that the three stay in sync. WebSocket messages use a hand-written JSON Schema that tests check against.
4. **TraCI is only called from the run's own thread.** Control commands go through `SessionControl` (Event and Lock). `sumo_screenshot` cameras capture inside `after_step_hook`.
5. **The camera is an observation source.**
   - `camera` mode: occupancy and Max-Pressure come from the camera.
   - `fused` mode: occupancy comes from the detectors; the camera adds information through `snapshot.camera` and the `get_camera_observation` tool.

---

## 4. Repository layout and ownership

> **Golden rule:** each agent edits only files in the area it owns. To change another area, write a request in your handoff file (section 8.3).

```
LLM-Assisted-Light/
  README.md                        original research README, DO NOT edit
  README_DOAN.md                   A0, Vietnamese version
  README_DOAN.en.md                A0, English version (this file)
  AGENTS.md, CLAUDE.md             A0
  contracts/                       A0
    openapi.json                   GENERATED: python -m backend.scripts.export_openapi
    ws_messages.schema.json        hand-written: WebSocket messages
  la_light/                        existing core, A1 (behavior unchanged)
    service/                       A1
      config.py                    RunConfig, LLMSettings, RunSummary
      session.py                   SimulationSession, SessionControl, AlertTracker
      controllers.py               LLM, MaxPressure, FixTime, Manual
      camera_provider.py           CameraAwareToolsAdapter, camera prompt
      messages.py                  WebSocket message builders, max_pressure()
      mock_session.py              MockSession, MOCK_LAYOUTS (taken from the real networks)
      tests/
  vision/                          A2
    types.py                       Detection, RoiConfig, CameraConfig
    detector.py                    VehicleDetector (interface), MockDetector, load_detector()
    custom_detector.py             PLUG THE TEAM'S MODEL IN HERE (T30)
    sources.py                     VideoFile, Rtsp, SumoScreenshot, Push, MockFrameSource
    counter.py                     LaneCounter: ROI to vehicle count and occupancy_est
    pipeline.py                    CameraPipeline: background thread, annotated JPEG
    check_detector.py              python -m vision.check_detector <image or video>
    tests/
  backend/                         A3
    requirements.txt, requirements-dev.txt
    app/
      main.py                      create_app(); run with uvicorn backend.app.main:app
      config.py, db.py, models.py, schemas.py, security.py, deps.py, errors.py
      api/                         auth, users, llm_profiles, cameras, locations, scenarios, runs, ws
      services/                    run_manager.py, camera_service.py, report_service.py
    scripts/export_openapi.py
    tests/
  frontend/                        A4
    src/api/                       client.ts, types.ts, schema.d.ts (GENERATED: npm run gen:api)
    src/auth, components, hooks, pages, utils, test
    package.json
  project_docs/                    A5 (docs/ is ignored by .gitignore, so this folder is used)
    SRS.md, architecture.md, test_plan.md, user_manual.md
    diagrams/*.puml
    handoff/A0.md ... A5.md        EVERY agent: one file per agent
  scenarios/                       existing, A1 (new event files can be created from the UI)
  Dockerfile, docker-compose.yml, .dockerignore, .env.example, requirements-sim.txt
  pytest.ini, ruff.toml, .github/workflows/ci.yml        A0
  run_*.py, analyze_tsc_results.py                       existing, DO NOT edit
```

---

## 5. Contracts

> All agents write code against the contracts. Contract changes go through A0 (section 8.4).
> - **REST:** the source of truth is `backend/app/schemas.py`; [contracts/openapi.json](contracts/openapi.json) is generated from it.
> - **WebSocket:** [contracts/ws_messages.schema.json](contracts/ws_messages.schema.json).

### 5.1 Conventions
- `movement_id` has the form `<edge>--<l|s|r>` (left turn, straight, right turn). Examples: `E0--s`, `-E1--l`.
- `phase_id` is an integer starting from 0 (the index of a green phase).
- `sim_time` is in simulation seconds. Wall-clock times use ISO 8601 UTC.
- Occupancy is a percentage from 0 to 100. **`null` means no data**, not zero.
- IDs carry a prefix: `run_`, `cam_`, `usr_`, `llm_`.
- REST errors always have the form `{"error": {"code": "RUN_ALREADY_ACTIVE", "message": "...", "details": {}}}`.

### 5.2 Python: control layer (provided by A1, used by A3)
```python
# la_light/service/config.py
@dataclass
class RunConfig:
    run_id: str
    scenario: Literal["3way", "4way"]
    event_config_path: str
    controller: Literal["llm", "maxpressure", "fixtime", "manual"]
    observation_source: Literal["detector", "camera", "fused"] = "detector"
    llm: LLMSettings | None = None              # required when controller == "llm"
    num_seconds: int | None = None              # None: run until all vehicles and events are done
    use_gui: bool = False
    output_dir: str = "results"                 # tripinfo is written to <output_dir>/<run_id>/
    tls_id: str = "J1"
    fixtime_green_seconds: int = 20
    camera_observation_provider: Callable[[], dict | None] | None = None   # returns a CameraObservation
    after_step_hook: Callable[[Any], None] | None = None                    # (traci_conn), runs in the simulation thread

# la_light/service/session.py  (MockSession has the same interface)
class SimulationSession:
    def __init__(self, config: RunConfig, on_event: Callable[[dict], None], env_factory=None, controller=None): ...
    def run(self) -> RunSummary: ...            # BLOCKS: call it from a worker thread
    # safe to call from other threads:
    def pause(self); def resume(self); def stop(self)
    def override_phase(self, phase_id: int, hold_steps: int, user_id: str); def clear_override(self)
```
- `on_event(msg)` receives complete messages as defined in section 5.5: `{type, run_id, ts, data}`.
- `RunSummary.metrics` is the output of `analyze_tsc_results.summarize_tripinfo`, shaped `{all, regular, special, ...}`. In mock mode it holds synthetic numbers and `"mock": true`.

### 5.3 Python: camera (provided by A2, used by A1 and A3)
```python
# vision/detector.py: PLUGIN. The team's model only has to match this interface.
class VehicleDetector(Protocol):
    def detect(self, frame: np.ndarray) -> list[Detection]: ...   # BGR uint8 frame, pixel coordinates

@dataclass(frozen=True)
class Detection: x1: float; y1: float; x2: float; y2: float; label: str = "car"; confidence: float = 1.0; track_id: int | None = None

# vision/types.py
@dataclass
class CameraConfig:
    camera_id: str
    source_type: Literal["video_file", "rtsp", "sumo_screenshot", "mock"]
    uri: str = ""                      # file, RTSP URL, SUMO view id, or "3way"/"4way" (mock)
    rois: list[RoiConfig] = []         # RoiConfig(movement_id, polygon=[(x, y), ...]) normalized to 0..1
    detector: Literal["mock", "custom"] = "mock"
    detector_options: dict = {}        # passed to the detector constructor (e.g. model_path)
    target_fps: float = 5.0
    confidence: float = 0.35
    anchor: Literal["bottom_center", "center"] = "bottom_center"   # the point that decides a box's ROI
    stale_seconds: float = 3.0         # no new frame for this long: status becomes "offline"

class CameraPipeline:
    def start(self); def stop(self)
    def latest_observation(self) -> dict      # CameraObservation (section 5.4)
    def latest_jpeg(self, annotated=True) -> bytes | None
    def push_frame(self, frame)               # only for the sumo_screenshot source
```

### 5.4 Data objects (JSON)

**CameraObservation**
```json
{"camera_id": "cam_01", "captured_at": "2026-12-06T08:00:00.000Z", "status": "ok", "fps": 4.8, "total_detections": 17,
 "movements": {"E0--s": {"vehicle_count": 5, "occupancy_est": 32.5, "classes": {"car": 3, "motorcycle": 2}}}}
```
- `status` is one of `ok`, `degraded`, `offline`.
- When `offline`, `movements` is `{}` (it may include `error`). The LLM must treat this as missing data.
- `occupancy_est` is the area where vehicle boxes overlap the ROI, divided by the ROI area, times 100.

**IntersectionState** (the `step.state` message)
```json
{"sim_time": 60.0, "current_phase_id": 1,
 "occupancy": {"E0--s": 12.5, "E2--s": null}, "occupancy_source": "detector",
 "detector_state": {"E0--s": "Work", "E2--s": "Not Work"},
 "emergency_vehicles": [{"id": "ambulance_00", "vehicle_type": "ambulance", "movement_id": "E0--l",
                         "distance_to_junction_m": 85.2, "speed_mps": 8.0, "waiting_time_s": 0.0,
                         "serving_phases": [1], "eligible_phases": [1], "priority": 1}],
 "accidents": [{"id": "accident_01", "edge_id": "-E1", "lane_id": "-E1_1", "lane_index": 1, "type": "parked_car",
                "inserted": true, "affected_movements": ["-E1--r"]}],
 "blocked_movements": [], "camera": null}
```

**Decision** (the `step.decision` message)
```json
{"step": 12, "sim_time": 60.0, "phase_id": 1, "source": "llm",
 "explanation": "Ambulance on E0--l 85 m away; phase 1 serves it.",
 "mp_phase_id": 0, "matches_mp": false,
 "tool_calls": [{"name": "get_emergency_vehicles", "arguments": {}, "success": true, "latency_ms": 3.1}],
 "llm_latency_ms": 2310.4, "decision_latency_ms": 2318.0, "override": null}
```
- `source` is one of `llm`, `traditional_fallback`, `maxpressure`, `fixtime`, `manual`, `manual_override`.
- During a forced phase: `override = {"user_id", "remaining_steps"}`.

### 5.5 WebSocket `/ws/runs/{run_id}?token=<jwt>`
Every message has the form `{"type", "run_id", "ts", "data"}`. Right after connecting, the server sends:
- `run.status` and `run.static`;
- the latest step (`step.state`, `step.decision`);
- `run.summary`, if the run has already ended.

| `type` | `data` | When |
|---|---|---|
| `run.status` | `{status, error}`; `status` is `queued`, `running`, `paused`, `stopping`, `finished`, `stopped` or `failed` | When the status changes |
| `run.static` | `{scenario, controller, observation_source, phase_count, phase_movements, permissive_movements, movements, layout, control_constraints}` | Once, at the start |
| `step.state` | IntersectionState | Every step, before the decision |
| `step.decision` | Decision | Every step |
| `event.alert` | `{level, code, message, details}`; `level` is `info`, `warning` or `error`; `code` is `EMERGENCY_APPROACHING`, `ACCIDENT`, `SENSOR_FAILURE`, `CAMERA_OFFLINE`, `LLM_FALLBACK` or `OVERRIDE` | When a situation starts (not repeated) |
| `run.summary` | RunSummary with `metrics` | At the end |

- When the client sends `{"type":"ping"}`, the server replies `{"type":"pong"}`.
- Close codes: `4401` (bad token), `4404` (run not found).
- **Control commands go through REST**, not through the WebSocket.

### 5.6 REST API
Prefix `/api`. Authentication uses a JWT Bearer token; `<img>` tags and download links pass it as `?token=` instead.

| Method | Path | Access | Description |
|---|---|---|---|
| GET | `/health` | public | `{status, version, sim_mode, active_run_id}` |
| POST | `/auth/login` | public | Takes `{username, password}`, returns `{access_token, user}` |
| GET | `/auth/me` | all | Current user |
| GET, POST | `/users` | admin | List, create users |
| PATCH | `/users/{id}` | admin | `{password?, role?, is_active?}`; admins cannot demote themselves |
| DELETE | `/users/{id}` | admin | Disables the account (no deletion) |
| GET | `/llm-profiles` | operator, admin | `api_key` is never returned; `api_key_hint` is included |
| POST, PATCH, DELETE | `/llm-profiles[/{id}]` | admin | Create, update, delete an LLM configuration |
| POST | `/llm-profiles/{id}/test` | admin | Returns `{ok, latency_ms, message}` |
| GET | `/cameras`, `/cameras/{id}` | all | Includes `rois`, `preview_running` |
| POST, PATCH, DELETE | `/cameras[/{id}]` | admin | A `mock` camera with `rois=null` gets default ROIs; PATCH `rois` replaces all of them |
| POST | `/cameras/{id}/preview/start`, `/stop` | operator, admin | Start, stop the preview |
| GET | `/cameras/{id}/observation` | all | CameraObservation |
| GET | `/cameras/{id}/snapshot.jpg?annotated=` | all | Returns 409 `NO_FRAME` if the camera is not running |
| GET | `/cameras/{id}/stream?annotated=` | all | MJPEG stream |
| GET | `/locations`, `/locations/{id}` | all | Map locations: `{name, address, latitude, longitude, scenario, camera_id}` plus `camera_name`, `camera_running`, `active_run_id`, `active_run_status` (the active run uses the location's camera) |
| POST, PATCH, DELETE | `/locations[/{id}]` | admin | The camera must have the same `scenario` (400 `CAMERA_SCENARIO_MISMATCH`); PATCH `camera_id: null` unlinks it |
| GET | `/scenarios` | all | `{name, movements, phase_movements, edges, event_configs[]}` |
| GET | `/scenarios/{s}/events/{name}` | all | `{name, path, content, yaml}` |
| POST | `/scenarios/{s}/events` | operator, admin | `{name, special_vehicles[], accidents[], sensor_failures[]}` |
| POST | `/runs` | operator, admin | Takes RunCreate, returns 201; returns 409 if another run is active |
| GET | `/runs?status=a,b&scenario=&controller=&limit=&offset=` | all | `{items, total}` |
| GET | `/runs/compare?ids=a,b` | all | `{rows: CompareRow[]}` |
| GET | `/runs/{id}` | all | Includes `static_info`, `summary` |
| GET | `/runs/{id}/steps?from_step=&limit=&include_state=` | all | Stored steps |
| GET | `/runs/{id}/overrides` | all | Override log |
| GET | `/runs/{id}/export?format=csv` or `json` | all | File export |
| POST | `/runs/{id}/pause`, `/resume`, `/stop` | operator, admin | Returns 409 `RUN_NOT_ACTIVE` if the run is not active |
| POST, DELETE | `/runs/{id}/override` | operator, admin | `{phase_id, hold_steps}` (1 to 100); written to `override_logs` |

**RunCreate:**
```json
{"scenario": "4way", "event_config": "scenarios/4way/events/special_vehicles_accident.yaml",
 "controller": "llm", "observation_source": "fused", "llm_profile_id": "llm_xxx", "camera_id": "cam_xxx",
 "num_seconds": 600, "use_gui": false, "fixtime_green_seconds": 20}
```
`event_config` accepts a full path, `name.yaml` or just `name`, but the file must be inside `scenarios/<scenario>/events/`.

### 5.7 Database
Tables:
- `users`, `llm_profiles`, `cameras`, `camera_rois`, `locations`, `runs`, `override_logs`;
- `run_steps`: state and decision stored as JSON, unique on `(run_id, step)`.

Details: [backend/app/models.py](backend/app/models.py). Diagram: [project_docs/diagrams/erd.puml](project_docs/diagrams/erd.puml).

---

## 6. Agent roles
Each role can be an AI agent or a team member. One person can hold several roles.

| Agent | Owns | Responsibilities |
|---|---|---|
| **A0** Lead / Integrator | `README_DOAN.md`, `README_DOAN.en.md`, `AGENTS.md`, `CLAUDE.md`, `contracts/`, Docker, `.env.example`, `.github/`, `.gitignore`, `pytest.ini`, `ruff.toml` | Contracts, CI, review and merge, conflict resolution, integration testing |
| **A1** Core / Simulation | `la_light/**`, `scenarios/**` (not `run_*.py`, `analyze_tsc_results.py`) | Session, controllers, mock, camera input for the LLM. Must not change the behavior of `la_light/env` and `la_light/llm` |
| **A2** Vision | `vision/**` | Frame sources, detector, ROI, pipeline. **T30: plug the team's model into `vision/custom_detector.py`** |
| **A3** Backend | `backend/**` | API, database, authentication, RunManager, CameraService, reports |
| **A4** Frontend | `frontend/**` | User interface. REST types must be **generated** from `contracts/openapi.json`, never redefined by hand |
| **A5** QA / Docs | `project_docs/**` (except other agents' handoff files), e2e | SRS, UML, test plan, user manual; checks that code matches the contracts |

### T30 guide (A2): plugging in the vehicle detector
1. Edit only [vision/custom_detector.py](vision/custom_detector.py):
   - In `__init__(model_path, confidence, **options)`, load the model.
   - In `detect(frame)`, return a `list[Detection]` in pixel coordinates.
   - There is an example in [project_docs/user_manual.md](project_docs/user_manual.md), section 4.
2. Put the weights in `models/` (ignored by .gitignore) and set `VISION_MODEL_PATH` in `.env`. If the model needs its own library (for example `ultralytics`), add it to `backend/requirements.txt` and record it in the A2 handoff file.
3. Check it:
   - Run `python -m vision.check_detector image.jpg`.
   - In the UI: open the Cameras page, choose the `custom` detector, click Preview.
4. Add a test to `vision/tests/` with a small sample image. Mark it `@pytest.mark.model` if it needs the weights (CI skips it).

---

## 7. Task board
Detailed status is in [project_docs/handoff/](project_docs/handoff/).

| ID | Owner | Task | Status |
|---|---|---|---|
| T01 | A0 | Contracts (`ws_messages.schema.json`, `openapi.json` generated from code) | Done |
| T02 | A0 | Repository skeleton, `.env.example`, Docker | Done |
| T03 | A0 | CI (python, sumo, frontend) | Done |
| T04 | A5 | SRS, use case diagram | Done |
| T10 | A1 | `MockSession` matching the contract | Done |
| T11 | A3 | FastAPI, database, models | Done |
| T12 | A3 | JWT, three roles, seeded admin account | Done |
| T13 | A3 | RunManager, `/runs`, WebSocket | Done |
| T14 | A4 | Frontend skeleton, client generated from OpenAPI, Login page | Done |
| T15 | A4 | Live monitoring page | Done |
| T16 | A2 | Simulated camera and detector, LaneCounter | Done |
| T20 | A1 | `SimulationSession` and controllers | Done |
| T21 | A1 | Rewrite `run_*.py` on top of the session | Not done: CLI kept unchanged so the research code is untouched (NFR06) |
| T22 | A1 | Thread-safe pause, resume, stop, override | Done |
| T23 | A3 | `SIM_MODE=real`, step persistence, `/steps` | Done |
| T24 | A3 | LLM configurations (encrypted keys), connection test, scenario and event API | Done |
| T25 | A4 | Runs, Run detail and replay, LLM configuration, Users, Scenarios pages | Done |
| T26 | A4 | Phase override, alerts | Done |
| **T30** | **A2 (team)** | **Plug the trained vehicle detector into `vision/custom_detector.py`** | **Remaining** |
| T31 | A2 | Video, RTSP and SUMO sources; CameraPipeline | Done |
| T32 | A2 | `occupancy_est` estimate | Done |
| T33 | A1 | Camera input for the LLM (`camera`, `fused`, new tool) | Done |
| T34 | A3 | `/cameras`, ROI, preview, MJPEG | Done |
| T35 | A4 | Cameras page, ROI editor | Done |
| T40 | A3 | Run comparison, CSV/JSON export | Done |
| T41 | A4 | Compare page | Done |
| T42 | A5 | UML (class, sequence, ERD, component) | Done (`.puml` files; PNG export pending) |
| T43 | A5 | Test plan and report | Done |
| T44 | A5 | User manual | Done (screenshots pending) |
| T45 | A0 | Final integration testing | Done (Docker build not yet tried) |
| T46 | A1 | Experiments: real LLM against MP and FixTime, with and without camera | Remaining, optional; needs an API key |
| T47 | A3, A4 | Traffic map: locations (`/locations`), Map page (Leaflet + OpenStreetMap), start a run from a location | Done |

---

## 8. Multi-agent workflow

### 8.1 Before starting a task
1. `git pull` on `main`. Re-read the relevant sections of this file and the `contracts/` folder.
2. Read `project_docs/handoff/*.md` of every agent your task depends on.
3. Write in your own handoff file, for example: `In progress: T30`.

### 8.2 Git
- One branch per task, named `agent/<AGENT_ID>/<TASK_ID>-<slug>`. Example: `agent/A2/T30-custom-detector`.
- Commit messages look like `[T30] Plug trained detector into CustomDetector`.
- Keep PRs small: one task per PR. The PR description gives the task ID, what changed, how to check it, and whether a contract changed.
- Rebase on `main` before opening a PR. **Never** force-push `main`. A0 merges once CI is green.

### 8.3 Handoff
Each agent writes **only to its own file**, `project_docs/handoff/<AGENT_ID>.md`, with these sections:
- `Done`
- `In progress`
- `Blocked`
- `Requests to others` (tag the agent, for example `@A1`)
- `Notes for consumers`: new environment variables, new libraries, decisions made.

### 8.4 Changing a contract
1. Write the request in your handoff file, tag `@A0`, and give the reason and a concrete proposal.
2. A0 makes the change in a **separate PR**:
   - REST: edit `backend/app/schemas.py`, run `python -m backend.scripts.export_openapi`, then `cd frontend && npm run gen:api`.
   - WebSocket: edit `ws_messages.schema.json`, `frontend/src/api/types.ts` and section 5 of both README files.
3. Prefer **adding optional fields**. Never rename or remove a field that is in use.

### 8.5 Mandatory rules
**Never:**
- Edit outside the area you own.
- Edit `README.md`, `run_*.py`, `la_light/env` or `la_light/llm` (unless A0 agrees and the reason is recorded).
- Commit `.env`, `config.yaml`, API keys, model weights (`*.pt`, `*.onnx`), large videos, `results/` or `*.db`.
- Hand-write REST types in the frontend, or hand-edit `contracts/openapi.json` or `schema.d.ts`.
- Call SUMO or TraCI outside the run's own thread.

**Always:**
- Make new features work in mock mode, with tests.
- When something is ambiguous, choose the simplest option that fits the contract, then record the decision in your handoff file.
- Write code and identifiers in English. The UI and the documents in `project_docs/` are in Vietnamese.

---

## 9. Setup and running
Run every command from the repository root. Verified on Windows 11 with Python 3.11 and Node 20.

### 9.1 Mock mode (no SUMO, no LLM)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000
```
Open http://localhost:8000 and log in as `admin` / `admin123`. The backend also serves the prebuilt UI in `frontend/dist`.

To work on the UI you need Node.js 20. The dev server runs at http://localhost:5173 and forwards `/api` and `/ws` to port 8000:
```powershell
cd frontend
npm install
npm run dev        # or npm run build to refresh frontend/dist
```
Quick demo walkthrough: [project_docs/user_manual.md](project_docs/user_manual.md), section 3.1.

### 9.2 Real SUMO
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-sim.txt
.\.venv\Scripts\python.exe -c "import sumo; print(sumo.SUMO_HOME)"
```
Then, in `.env`:
- set `SIM_MODE=real`;
- add a line `SUMO_HOME=<the printed path>`.

The `llm` controller also needs an LLM configuration, created on the LLM configuration page. For Gemini, the Base URL is `https://generativelanguage.googleapis.com/v1beta/openai/`.

### 9.3 Docker
```bash
docker compose up --build                                # http://localhost:8000, mock mode
INSTALL_SUMO=true SIM_MODE=real docker compose up --build
```

### 9.4 Original research CLI (still works as before)
```bash
python run_maxpressure.py --scenario 4way --event-config scenarios/4way/events/special_vehicles_accident.yaml --num-seconds 300
python run_llm_tsc.py    --scenario 4way --event-config scenarios/4way/events/special_vehicles_accident.yaml
```

---

## 10. Testing and Definition of Done

```bash
ruff check la_light/service vision backend && ruff format --check la_light/service vision backend
python -m backend.scripts.export_openapi --check
pytest -m "not sumo and not llm"                          # 63 tests, about 35 seconds
pytest -m sumo                                            # 4 tests, needs SUMO and SUMO_HOME
cd frontend && npm run lint && npm test && npm run build
```
- **Markers:** `sumo` (needs SUMO), `llm` (needs a real API key), `model` (needs detector weights). CI runs the mock and SUMO tests only.
- **Contract tests:** every WebSocket message from `SimulationSession`, `MockSession` and the backend is checked against `ws_messages.schema.json`.
- **Latest results and fixed bugs:** [project_docs/test_plan.md](project_docs/test_plan.md).

**Definition of Done, for every task:**
1. The task goal is met, with tests, and CI is green.
2. It works in mock mode.
3. It matches the contracts; no contract changes outside the process in section 8.4.
4. No secrets or large files in the commit.
5. The handoff file is updated (`Done` and `Notes for consumers`).

---

## 11. Course deliverables

| Document | File | Status |
|---|---|---|
| Software Requirements Specification, detailed use cases | [project_docs/SRS.md](project_docs/SRS.md) | Done |
| Use case diagram | [diagrams/use_case.puml](project_docs/diagrams/use_case.puml) | Done |
| Architecture, component diagram | [architecture.md](project_docs/architecture.md), [component.puml](project_docs/diagrams/component.puml) | Done |
| Class diagram | [class.puml](project_docs/diagrams/class.puml) | Done |
| Sequence diagrams UC06, UC08, UC09 | [seq_start_run](project_docs/diagrams/seq_start_run.puml), [seq_live_monitor](project_docs/diagrams/seq_live_monitor.puml), [seq_override](project_docs/diagrams/seq_override.puml) | Done |
| ERD | [erd.puml](project_docs/diagrams/erd.puml) | Done |
| API design | [contracts/openapi.json](contracts/openapi.json); Swagger UI at http://localhost:8000/docs | Done |
| Test plan and report | [test_plan.md](project_docs/test_plan.md) | Done |
| User manual | [user_manual.md](project_docs/user_manual.md) | Done (screenshots pending) |
| Project plan, task assignment | Sections 6 and 7 of this file, plus the handoff files | Done |

The documents in `project_docs/` are written in Vietnamese. To export the diagrams to PNG, use the PlantUML extension for VS Code, or run `java -jar plantuml.jar -tpng -charset UTF-8 project_docs/diagrams/*.puml`.

---

## 12. Risks and technical notes

| Risk | Mitigation |
|---|---|
| TraCI is not thread-safe | All SUMO calls run only in the `run-<id>` thread; only one run is active at a time |
| Windows error `DLL load failed while importing _libsumo` | Python's `sqlite3.dll` is older than the one SUMO needs. With `SIM_MODE=real`, the backend loads `libsumo` before SQLite (`main.preload_libsumo`). Custom scripts must also `import libsumo` before using `sqlite3` |
| TSHub starts SUMO with `--random` | Do not compare phase sequences between two runs. For a fair comparison, run several times and average |
| Each LLM decision takes a few seconds | The UI shows the latency; the simulation does not need to run in real time |
| API quota exhausted (for example the free Gemini tier) or network loss | Automatic fallback to Max-Pressure with an `LLM_FALLBACK` alert. Prefer a Flash-Lite model, fewer tool rounds and short runs |
| Slow detector model | The pipeline keeps only the latest frame. Status becomes `degraded` when FPS drops below 50% of the target |
| General-purpose models cannot tell ambulances apart | Priority vehicles come from the simulation (assumes V2X). If the team's model has an `ambulance` label, it shows up in `classes` |
| A real-world video does not match the SUMO junction | For demos, use the `fused` observation source. `camera` mode only illustrates the pipeline |
| `sumo_screenshot` cameras need a display | Requires `SIM_MODE=real` and `use_gui=true`. On a headless server, use Xvfb or `video_file` |
| ROIs drift when the camera angle changes | ROIs are stored normalized to 0..1; redraw them on the Cameras page |
| Token in image URLs (`?token=`) | Acceptable on an internal network. A public deployment should use HttpOnly cookies |
