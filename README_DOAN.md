# 🚦 SmartLight Control Center — Đồ án Công nghệ Phần mềm

> **Phần mềm điều khiển giao thông tích hợp camera và LLM**
>
> Đây là **nguồn sự thật duy nhất** cho cả nhóm lẫn các AI agent làm việc trên repo. Mọi agent **phải đọc file này trước khi làm một task**.
> README gốc ([README.md](README.md)) mô tả lõi nghiên cứu LA-Light: **không sửa file đó**.

**Trạng thái (06/12/2026):** hệ thống đã chạy được đầy đủ: backend, frontend, camera, LLM, SUMO thật, tài liệu. Chỉ còn **T30: gắn model nhận diện xe của nhóm** vào [vision/custom_detector.py](vision/custom_detector.py) (xem mục 6, A2) và T46 (thực nghiệm với LLM thật, tùy chọn). Chi tiết ở [project_docs/handoff/](project_docs/handoff/).

---

## Mục lục
1. [Tổng quan sản phẩm](#1-tổng-quan-sản-phẩm)
2. [Yêu cầu](#2-yêu-cầu)
3. [Kiến trúc](#3-kiến-trúc)
4. [Cấu trúc thư mục và quyền sở hữu](#4-cấu-trúc-thư-mục-và-quyền-sở-hữu)
5. [Hợp đồng giao tiếp (Contracts)](#5-hợp-đồng-giao-tiếp-contracts)
6. [Vai trò các agent](#6-vai-trò-các-agent)
7. [Bảng task](#7-bảng-task)
8. [Quy trình làm việc đa agent](#8-quy-trình-làm-việc-đa-agent)
9. [Cài đặt và chạy](#9-cài-đặt-và-chạy)
10. [Kiểm thử và Definition of Done](#10-kiểm-thử-và-definition-of-done)
11. [Tài liệu nộp môn CNPM](#11-tài-liệu-nộp-môn-cnpm)
12. [Rủi ro và lưu ý kỹ thuật](#12-rủi-ro-và-lưu-ý-kỹ-thuật)

---

## 1. Tổng quan sản phẩm

### 1.1 Bài toán
Đèn cố định hoặc thuật toán cổ điển (Max-Pressure) xử lý kém các tình huống bất thường như xe cứu thương, tai nạn chặn làn hay cảm biến hỏng. Lõi **LA-Light** có sẵn trong repo cho một LLM đóng vai "cảnh sát giao thông": gọi công cụ để quan sát, rồi chọn pha đèn kèm giải thích. Lõi này chỉ có CLI, không có camera, giao diện hay hệ thống quản lý.

### 1.2 Sản phẩm
**SmartLight Control Center** là ứng dụng web cho trung tâm điều hành giao thông:
- **Giám sát trực tiếp** một nút giao: đèn, mật độ từng hướng, xe ưu tiên, sự cố, hình camera có khung nhận diện xe.
- **Điều khiển bằng LLM** có giải thích từng quyết định, tự chuyển sang Max-Pressure khi LLM lỗi; người vận hành **ép pha** được khi cần.
- **Đếm xe bằng camera** (bộ nhận diện có thể thay thế bằng model của nhóm) và đưa vào LLM như một nguồn quan sát.
- **Chạy kịch bản** tai nạn, xe ưu tiên, hỏng cảm biến; **so sánh** LLM, Max-Pressure và đèn cố định.
- **Quản lý** người dùng (3 vai trò), camera và vùng ROI, cấu hình LLM, kịch bản sự kiện, lịch sử chạy.

### 1.3 Phạm vi

| Trong phạm vi | Ngoài phạm vi |
|---|---|
| Một nút giao mỗi lần chạy (`3way`, `4way`) | Điều phối nhiều nút giao |
| Ra quyết định trên mô phỏng SUMO (`SIM_MODE=real`) hoặc dữ liệu giả lập (`mock`) | Kết nối tủ điều khiển đèn thật |
| Camera: file video, RTSP, ảnh chụp SUMO-GUI, camera giả lập | Lắp đặt camera ngoài thực địa |
| Một lần chạy hoạt động tại một thời điểm | Nhiều phiên song song |
| Bộ nhận diện xe dạng plugin (`mock` hoặc model của nhóm) | Huấn luyện model trong phần mềm |

---

## 2. Yêu cầu
Bản đầy đủ: [project_docs/SRS.md](project_docs/SRS.md).

**Tác nhân:** Admin, Operator (người vận hành), Viewer (người xem); hệ thống ngoài: dịch vụ LLM, SUMO, Camera.

| ID | Use case | Actor |
|---|---|---|
| UC01 | Đăng nhập / đăng xuất | Tất cả |
| UC02 | Quản lý người dùng & phân quyền | Admin |
| UC03 | Quản lý cấu hình LLM (+ kiểm tra kết nối) | Admin |
| UC04 | Quản lý camera & vẽ ROI (+ xem trước) | Admin (xem trước: Operator) |
| UC05 | Quản lý kịch bản sự kiện | Operator |
| UC06 | Tạo & bắt đầu lần chạy | Operator |
| UC07 | Tạm dừng / tiếp tục / dừng | Operator |
| UC08 | Giám sát trực tiếp | Viewer |
| UC09 | Can thiệp thủ công (ép pha N bước) | Operator |
| UC10 | Lịch sử & phát lại từng bước | Viewer |
| UC11 | So sánh & xuất CSV/JSON | Viewer |

Yêu cầu chức năng FR01–FR13 và phi chức năng NFR01–NFR08 kèm ca kiểm thử tương ứng nằm trong SRS mục 4–5. Yêu cầu quan trọng nhất cho đa agent là **NFR01**: mọi thứ phải chạy được ở chế độ mock, không cần SUMO, LLM hay GPU.

---

## 3. Kiến trúc
Bản đầy đủ: [project_docs/architecture.md](project_docs/architecture.md) và sơ đồ trong [project_docs/diagrams/](project_docs/diagrams/).

```
┌──────────────────── frontend/ (React 18 + Vite + TS + Tailwind) ──────────────────────┐
│ Login │ Giám sát │ Lần chạy │ Chi tiết/phát lại │ So sánh │ Camera/ROI │ Kịch bản │ … │
└───────────┬───────────────────────────────────────────▲───────────────────────────────┘
            │ REST /api/* (JWT)                         │ WebSocket /ws/runs/{id}?token=
            ▼                                           │ MJPEG /api/cameras/{id}/stream
┌──────────────────── backend/app (FastAPI, 1 tiến trình) ─┴────────────────────────────┐
│ api/ → services/ (RunManager, CameraService, report) → models.py (SQLAlchemy) → SQLite│
└──────────┬─────────────────────── worker thread ────────────────┬────── thread/camera ─┘
           ▼                                                      ▼
┌─ la_light/service ───────────────────────────────┐   ┌─ vision/ ─────────────────────┐
│ SimulationSession | MockSession                  │◄──│ CameraPipeline:               │
│ Controllers: llm | maxpressure | fixtime | manual│   │ FrameSource → VehicleDetector │
│ CameraAwareToolsAdapter (+get_camera_observation)│   │ (mock | custom) → LaneCounter │
└──────────┬───────────────────────────────────────┘   └───────────────────────────────┘
           ▼
┌─ la_light/env + la_light/llm (LÕI CÓ SẴN, không sửa) ─┐    ┌─ LLM API (OpenAI-compatible) ─┐
│ TSHub + SUMO + sự kiện │ ReAct agent + tools          │───►│ GPT / DeepSeek / Ollama …    │
└───────────────────────────────────────────────────────┘    └──────────────────────────────┘
```

### 3.1 Công nghệ

| Tầng | Công nghệ |
|---|---|
| Lõi mô phỏng | Python ≥ 3.10, SUMO (wheel `eclipse-sumo`), TransSimHub |
| Vision | OpenCV (headless), shapely; detector dạng plugin |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (WAL), python-jose (JWT), passlib/bcrypt, cryptography (Fernet), uvicorn |
| Frontend | React 18, Vite 5, TypeScript, TailwindCSS, React Router, TanStack Query, Recharts; `openapi-typescript` |
| Kiểm thử | pytest, pytest-cov, jsonschema, httpx/TestClient; Vitest + Testing Library; Playwright (e2e, chạy tay) |
| Chất lượng code | ruff (`ruff.toml`), ESLint + `tsc` |
| Triển khai | `Dockerfile` (một container: API + frontend đã build), `docker-compose.yml`; CI GitHub Actions |

### 3.2 Quyết định thiết kế
1. **Không sửa lõi.** `la_light/service` bọc vòng lặp của `run_llm_tsc.py` (cùng thủ tục: agent → nhắc lại một lần → Max-Pressure). Các CLI `run_*.py` giữ nguyên.
2. **Mock-first.** `MockSession`, `MockDetector` và camera giả lập dùng cấu trúc nút giao lấy từ mạng SUMO thật, nên frontend và backend làm được mà không cần SUMO.
3. **OpenAPI sinh từ code** (`backend/app/schemas.py` → `contracts/openapi.json` → `frontend/src/api/schema.d.ts`); CI kiểm tra không lệch. WebSocket có JSON Schema viết tay, được test đối chiếu.
4. **TraCI chỉ chạy trong luồng của lần chạy.** Các lệnh điều khiển đi qua `SessionControl` (Event + Lock). Camera `sumo_screenshot` chụp ảnh trong `after_step_hook`.
5. **Camera là một nguồn quan sát.** `camera`: occupancy và Max-Pressure tính từ camera. `fused`: occupancy từ cảm biến, camera bổ sung qua `snapshot.camera` và tool `get_camera_observation`.

---

## 4. Cấu trúc thư mục và quyền sở hữu

> **Quy tắc vàng:** mỗi agent chỉ sửa file trong vùng mình sở hữu. Cần sửa vùng khác thì ghi yêu cầu vào handoff (mục 8.3).

```
LLM-Assisted-Light/
├── README.md                     # README nghiên cứu gốc — KHÔNG sửa
├── README_DOAN.md, AGENTS.md, CLAUDE.md          # A0
├── contracts/                    # A0
│   ├── openapi.json              #   SINH TỪ CODE: python -m backend.scripts.export_openapi
│   └── ws_messages.schema.json   #   viết tay: message WebSocket
├── la_light/                     # Lõi có sẵn — A1 (không đổi hành vi)
│   └── service/                  # A1
│       ├── config.py             #   RunConfig, LLMSettings, RunSummary
│       ├── session.py            #   SimulationSession, SessionControl, AlertTracker
│       ├── controllers.py        #   LLM / MaxPressure / FixTime / Manual
│       ├── camera_provider.py    #   CameraAwareToolsAdapter + prompt camera
│       ├── messages.py           #   dựng message WS, max_pressure()
│       ├── mock_session.py       #   MockSession + MOCK_LAYOUTS (từ mạng thật)
│       └── tests/
├── vision/                       # A2
│   ├── types.py                  #   Detection, RoiConfig, CameraConfig
│   ├── detector.py               #   VehicleDetector (interface), MockDetector, load_detector()
│   ├── custom_detector.py        #   ★ CHỖ GẮN MODEL CỦA NHÓM (T30)
│   ├── sources.py                #   VideoFile / Rtsp / SumoScreenshot / Push / MockFrameSource
│   ├── counter.py                #   LaneCounter (ROI → số xe, occupancy_est)
│   ├── pipeline.py               #   CameraPipeline (luồng nền, JPEG có chú thích)
│   ├── check_detector.py         #   python -m vision.check_detector <ảnh|video>
│   └── tests/
├── backend/                      # A3
│   ├── requirements.txt, requirements-dev.txt
│   ├── app/
│   │   ├── main.py               #   create_app(), uvicorn backend.app.main:app
│   │   ├── config.py  db.py  models.py  schemas.py  security.py  deps.py  errors.py
│   │   ├── api/                  #   auth, users, llm_profiles, cameras, scenarios, runs, ws
│   │   └── services/             #   run_manager.py, camera_service.py, report_service.py
│   ├── scripts/export_openapi.py
│   └── tests/
├── frontend/                     # A4
│   ├── src/api/                  #   client.ts, types.ts, schema.d.ts (SINH: npm run gen:api)
│   ├── src/{auth,components,hooks,pages,utils,test}/
│   └── package.json
├── project_docs/                 # A5 (docs/ bị .gitignore nên dùng thư mục này)
│   ├── SRS.md  architecture.md  test_plan.md  user_manual.md
│   ├── diagrams/*.puml
│   └── handoff/A0.md … A5.md     # MỌI agent: mỗi agent một file
├── scenarios/                    # Có sẵn — A1 (file sự kiện mới có thể tạo từ giao diện)
├── Dockerfile  docker-compose.yml  .dockerignore  .env.example  requirements-sim.txt
├── pytest.ini  ruff.toml  .github/workflows/ci.yml      # A0
└── run_*.py  analyze_tsc_results.py                     # Có sẵn — KHÔNG sửa
```

---

## 5. Hợp đồng giao tiếp (Contracts)

> Code đúng theo contract. Muốn đổi thì đi qua A0 (mục 8.4).
> **REST:** nguồn sự thật là `backend/app/schemas.py`; [contracts/openapi.json](contracts/openapi.json) được sinh ra từ đó. **WebSocket:** [contracts/ws_messages.schema.json](contracts/ws_messages.schema.json).

### 5.1 Quy ước chung
- `movement_id` = `<edge>--<l|s|r>`, ví dụ `E0--s`, `-E1--l`.
- `phase_id` là số nguyên ≥ 0 (chỉ số pha xanh). `sim_time` tính bằng giây. Thời gian thực dùng ISO 8601 UTC.
- Occupancy tính bằng % (0–100). **`null` = không có dữ liệu**, không phải 0.
- ID có tiền tố: `run_…`, `cam_…`, `usr_…`, `llm_…`.
- Lỗi REST luôn có dạng `{"error": {"code": "RUN_ALREADY_ACTIVE", "message": "...", "details": {}}}`.

### 5.2 Python: lõi service (A1 → A3)
```python
# la_light/service/config.py
@dataclass
class RunConfig:
    run_id: str
    scenario: Literal["3way", "4way"]
    event_config_path: str
    controller: Literal["llm", "maxpressure", "fixtime", "manual"]
    observation_source: Literal["detector", "camera", "fused"] = "detector"
    llm: LLMSettings | None = None              # bắt buộc khi controller == "llm"
    num_seconds: int | None = None              # None = chạy đến khi hết xe và hết sự kiện
    use_gui: bool = False
    output_dir: str = "results"                 # tripinfo ghi vào <output_dir>/<run_id>/
    tls_id: str = "J1"
    fixtime_green_seconds: int = 20
    camera_observation_provider: Callable[[], dict | None] | None = None   # trả CameraObservation
    after_step_hook: Callable[[Any], None] | None = None                    # (traci_conn), luồng mô phỏng

# la_light/service/session.py  (MockSession có cùng interface)
class SimulationSession:
    def __init__(self, config: RunConfig, on_event: Callable[[dict], None], env_factory=None, controller=None): ...
    def run(self) -> RunSummary: ...            # CHẶN — gọi trong worker thread
    # an toàn khi gọi từ luồng khác:
    def pause(self); def resume(self); def stop(self)
    def override_phase(self, phase_id: int, hold_steps: int, user_id: str); def clear_override(self)
```
`on_event(msg)` nhận **message hoàn chỉnh** của mục 5.5 (`{type, run_id, ts, data}`). `RunSummary.metrics` là kết quả của `analyze_tsc_results.summarize_tripinfo` (`{all, regular, special, ...}`); ở chế độ mock là số liệu giả có `"mock": true`.

### 5.3 Python: vision (A2 → A1, A3)
```python
# vision/detector.py — PLUGIN: model của nhóm chỉ cần đúng interface này
class VehicleDetector(Protocol):
    def detect(self, frame: np.ndarray) -> list[Detection]: ...   # frame BGR uint8; toạ độ pixel

@dataclass(frozen=True)
class Detection: x1: float; y1: float; x2: float; y2: float; label: str = "car"; confidence: float = 1.0; track_id: int | None = None

# vision/types.py
@dataclass
class CameraConfig:
    camera_id: str
    source_type: Literal["video_file", "rtsp", "sumo_screenshot", "mock"]
    uri: str = ""                      # file / URL RTSP / view id SUMO / "3way"|"4way" (mock)
    rois: list[RoiConfig] = []         # RoiConfig(movement_id, polygon=[(x, y), ...] chuẩn hóa 0..1)
    detector: Literal["mock", "custom"] = "mock"
    detector_options: dict = {}        # truyền vào constructor của detector (vd. model_path)
    target_fps: float = 5.0
    confidence: float = 0.35
    anchor: Literal["bottom_center", "center"] = "bottom_center"   # điểm quyết định xe thuộc ROI nào
    stale_seconds: float = 3.0         # quá lâu không có khung hình → "offline"

class CameraPipeline:
    def start(self); def stop(self)
    def latest_observation(self) -> dict      # CameraObservation (5.4)
    def latest_jpeg(self, annotated=True) -> bytes | None
    def push_frame(self, frame)               # chỉ cho nguồn sumo_screenshot
```

### 5.4 Đối tượng dữ liệu (JSON)

**CameraObservation**
```json
{"camera_id": "cam_01", "captured_at": "2026-12-06T08:00:00.000Z", "status": "ok", "fps": 4.8, "total_detections": 17,
 "movements": {"E0--s": {"vehicle_count": 5, "occupancy_est": 32.5, "classes": {"car": 3, "motorcycle": 2}}}}
```
`status` ∈ `ok | degraded | offline`. Khi `offline`, `movements = {}` (có thể kèm `error`), và LLM phải coi đó là thiếu dữ liệu. `occupancy_est` = diện tích(hợp các hộp xe ∩ ROI) / diện tích(ROI) × 100.

**IntersectionState** (`step.state`)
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

**Decision** (`step.decision`)
```json
{"step": 12, "sim_time": 60.0, "phase_id": 1, "source": "llm",
 "explanation": "Ambulance on E0--l 85 m away; phase 1 serves it.",
 "mp_phase_id": 0, "matches_mp": false,
 "tool_calls": [{"name": "get_emergency_vehicles", "arguments": {}, "success": true, "latency_ms": 3.1}],
 "llm_latency_ms": 2310.4, "decision_latency_ms": 2318.0, "override": null}
```
`source` ∈ `llm | traditional_fallback | maxpressure | fixtime | manual | manual_override`. Khi đang ép pha, `override = {"user_id", "remaining_steps"}`.

### 5.5 WebSocket `/ws/runs/{run_id}?token=<jwt>`
Mọi message có dạng `{"type", "run_id", "ts", "data"}`. Sau khi kết nối, server gửi ngay `run.status`, `run.static`, bước gần nhất (`step.state`, `step.decision`) và `run.summary` nếu lần chạy đã kết thúc.

| `type` | `data` | Khi nào |
|---|---|---|
| `run.status` | `{status: queued\|running\|paused\|stopping\|finished\|stopped\|failed, error}` | Khi trạng thái đổi |
| `run.static` | `{scenario, controller, observation_source, phase_count, phase_movements, permissive_movements, movements, layout, control_constraints}` | Một lần lúc bắt đầu |
| `step.state` | IntersectionState | Mỗi bước, trước quyết định |
| `step.decision` | Decision | Mỗi bước |
| `event.alert` | `{level: info\|warning\|error, code, message, details}`; `code` ∈ `EMERGENCY_APPROACHING, ACCIDENT, SENSOR_FAILURE, CAMERA_OFFLINE, LLM_FALLBACK, OVERRIDE` | Khi tình huống bắt đầu (không lặp lại) |
| `run.summary` | RunSummary + `metrics` | Khi kết thúc |

Client gửi `{"type":"ping"}` thì nhận `{"type":"pong"}`. Mã đóng kết nối: `4401` (token sai), `4404` (không có lần chạy). **Lệnh điều khiển đi qua REST.**

### 5.6 REST API (tiền tố `/api`, JWT Bearer hoặc `?token=` cho `<img>`/tải file)

| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| GET | `/health` | public | `{status, version, sim_mode, active_run_id}` |
| POST | `/auth/login` | public | `{username, password}` → `{access_token, user}` |
| GET | `/auth/me` | all | |
| GET, POST | `/users` | admin | |
| PATCH | `/users/{id}` | admin | `{password?, role?, is_active?}`; không tự hạ quyền mình |
| DELETE | `/users/{id}` | admin | Khóa tài khoản (không xóa) |
| GET | `/llm-profiles` | operator, admin | `api_key` không bao giờ trả về; có `api_key_hint` |
| POST / PATCH / DELETE | `/llm-profiles[/{id}]` | admin | |
| POST | `/llm-profiles/{id}/test` | admin | `{ok, latency_ms, message}` |
| GET | `/cameras`, `/cameras/{id}` | all | kèm `rois`, `preview_running` |
| POST / PATCH / DELETE | `/cameras[/{id}]` | admin | Camera `mock`: `rois=null` → ROI mặc định; PATCH `rois` thay toàn bộ |
| POST | `/cameras/{id}/preview/start` \| `stop` | operator, admin | |
| GET | `/cameras/{id}/observation` | all | CameraObservation |
| GET | `/cameras/{id}/snapshot.jpg?annotated=` | all | 409 `NO_FRAME` nếu camera chưa chạy |
| GET | `/cameras/{id}/stream?annotated=` | all | MJPEG |
| GET | `/scenarios` | all | `{name, movements, phase_movements, edges, event_configs[]}` |
| GET | `/scenarios/{s}/events/{name}` | all | `{name, path, content, yaml}` |
| POST | `/scenarios/{s}/events` | operator, admin | `{name, special_vehicles[], accidents[], sensor_failures[]}` |
| POST | `/runs` | operator, admin | RunCreate → 201; 409 nếu đang có lần chạy khác |
| GET | `/runs?status=a,b&scenario=&controller=&limit=&offset=` | all | `{items, total}` |
| GET | `/runs/compare?ids=a,b` | all | `{rows: CompareRow[]}` |
| GET | `/runs/{id}` | all | kèm `static_info`, `summary` |
| GET | `/runs/{id}/steps?from_step=&limit=&include_state=` | all | |
| GET | `/runs/{id}/overrides` | all | |
| GET | `/runs/{id}/export?format=csv\|json` | all | |
| POST | `/runs/{id}/pause` \| `resume` \| `stop` | operator, admin | 409 `RUN_NOT_ACTIVE` |
| POST, DELETE | `/runs/{id}/override` | operator, admin | `{phase_id, hold_steps 1..100}`; ghi `override_logs` |

**RunCreate:**
```json
{"scenario": "4way", "event_config": "scenarios/4way/events/special_vehicles_accident.yaml",
 "controller": "llm", "observation_source": "fused", "llm_profile_id": "llm_…", "camera_id": "cam_…",
 "num_seconds": 600, "use_gui": false, "fixtime_green_seconds": 20}
```
`event_config` nhận cả đường dẫn đầy đủ, `tên.yaml` hoặc `tên`, nhưng phải nằm trong `scenarios/<scenario>/events/`.

### 5.7 Cơ sở dữ liệu
`users`, `llm_profiles`, `cameras`, `camera_rois`, `runs`, `run_steps` (state + decision dạng JSON, duy nhất theo `(run_id, step)`), `override_logs`. Chi tiết: [backend/app/models.py](backend/app/models.py), sơ đồ [project_docs/diagrams/erd.puml](project_docs/diagrams/erd.puml).

---

## 6. Vai trò các agent
Mỗi vai trò là một AI agent hoặc một thành viên trong nhóm; một người có thể đảm nhận nhiều vai.

| Agent | Sở hữu | Trách nhiệm |
|---|---|---|
| **A0** Lead / Integrator | `README_DOAN.md`, `AGENTS.md`, `CLAUDE.md`, `contracts/`, Docker, `.env.example`, `.github/`, `.gitignore`, `pytest.ini`, `ruff.toml` | Contract, CI, review/merge, xử lý xung đột, kiểm thử tích hợp |
| **A1** Core / Simulation | `la_light/**`, `scenarios/**` (không sửa `run_*.py`, `analyze_tsc_results.py`) | Session, controller, mock, camera cho LLM. Không đổi hành vi `la_light/env`, `la_light/llm` |
| **A2** Vision | `vision/**` | Nguồn hình, detector, ROI, pipeline. **T30: gắn model của nhóm vào `vision/custom_detector.py`** |
| **A3** Backend | `backend/**` | API, DB, xác thực, RunManager, CameraService, báo cáo |
| **A4** Frontend | `frontend/**` | Giao diện. Kiểu REST **sinh** từ `contracts/openapi.json`, không tự định nghĩa lại |
| **A5** QA / Docs | `project_docs/**` (trừ handoff của agent khác), e2e | SRS, UML, test plan, hướng dẫn sử dụng, kiểm tra code khớp contract |

### Hướng dẫn riêng cho T30 (A2): gắn model nhận diện xe
1. Sửa **chỉ** [vision/custom_detector.py](vision/custom_detector.py): load model trong `__init__(model_path, confidence, **options)`, và trả `list[Detection]` (toạ độ pixel) trong `detect(frame)`. Có ví dụ ở [project_docs/user_manual.md](project_docs/user_manual.md) mục 4.
2. Trọng số đặt trong `models/` (bị .gitignore) và khai báo `VISION_MODEL_PATH` trong `.env`. Thêm thư viện của model (vd. `ultralytics`) vào `backend/requirements.txt`, rồi ghi lại trong handoff A2.
3. Kiểm tra: `python -m vision.check_detector anh.jpg`, rồi trên giao diện: *Camera* → detector `custom` → *Xem trước*.
4. Thêm test vào `vision/tests/` với một ảnh mẫu nhỏ, đánh dấu `@pytest.mark.model` nếu cần trọng số (CI sẽ bỏ qua).

---

## 7. Bảng task
Trạng thái chi tiết ở [project_docs/handoff/](project_docs/handoff/). ✅ xong · ⏳ còn lại · ⏭ không làm (có lý do).

| ID | Owner | Task | TT |
|---|---|---|---|
| T01 | A0 | Contracts (`ws_messages.schema.json`, `openapi.json` sinh từ code) | ✅ |
| T02 | A0 | Khung repo, `.env.example`, Docker | ✅ |
| T03 | A0 | CI (python, sumo, frontend) | ✅ |
| T04 | A5 | SRS + use case | ✅ |
| T10 | A1 | `MockSession` đúng contract | ✅ |
| T11 | A3 | FastAPI + DB + models | ✅ |
| T12 | A3 | JWT + 3 vai trò + seed admin | ✅ |
| T13 | A3 | RunManager + `/runs` + WebSocket | ✅ |
| T14 | A4 | Khung frontend + client sinh từ OpenAPI + Login | ✅ |
| T15 | A4 | Dashboard trực tiếp | ✅ |
| T16 | A2 | Mock camera/detector + LaneCounter | ✅ |
| T20 | A1 | `SimulationSession` + controllers | ✅ |
| T21 | A1 | Viết lại `run_*.py` dùng session | ⏭ giữ nguyên CLI để không đụng code nghiên cứu (NFR06) |
| T22 | A1 | pause/resume/stop/override an toàn luồng | ✅ |
| T23 | A3 | `SIM_MODE=real` + lưu bước + `/steps` | ✅ |
| T24 | A3 | Cấu hình LLM (mã hóa) + test kết nối; scenarios/events API | ✅ |
| T25 | A4 | Lần chạy, Chi tiết/phát lại, Cấu hình LLM, Người dùng, Kịch bản | ✅ |
| T26 | A4 | Ép pha + cảnh báo | ✅ |
| **T30** | **A2 (nhóm)** | **Gắn model nhận diện xe đã train vào `vision/custom_detector.py`** | ⏳ |
| T31 | A2 | Nguồn video/RTSP/SUMO + CameraPipeline | ✅ |
| T32 | A2 | Ước lượng `occupancy_est` | ✅ |
| T33 | A1 | Camera cho LLM (`camera`/`fused`, tool mới) | ✅ |
| T34 | A3 | `/cameras` + ROI + preview + MJPEG | ✅ |
| T35 | A4 | Trang Camera + vẽ ROI | ✅ |
| T40 | A3 | So sánh + xuất CSV/JSON | ✅ |
| T41 | A4 | Trang So sánh | ✅ |
| T42 | A5 | UML (lớp, tuần tự, ERD, thành phần) | ✅ (`.puml`; còn xuất PNG) |
| T43 | A5 | Test plan + báo cáo | ✅ |
| T44 | A5 | Hướng dẫn sử dụng | ✅ (còn chèn ảnh chụp màn hình) |
| T45 | A0 | Kiểm thử tích hợp cuối | ✅ (Docker chưa build thử) |
| T46 | A1 | Thực nghiệm LLM thật vs MP vs FixTime (± camera) | ⏳ tùy chọn, cần API key |

---

## 8. Quy trình làm việc đa agent

### 8.1 Trước khi bắt đầu một task
1. `git pull` trên `main`; đọc lại các mục liên quan của file này và `contracts/`.
2. Đọc `project_docs/handoff/*.md` của các agent mà task của bạn phụ thuộc.
3. Ghi vào handoff của mình: `In progress: T30`.

### 8.2 Git
- Mỗi task một nhánh `agent/<AGENT_ID>/<TASK_ID>-<slug>`, ví dụ `agent/A2/T30-custom-detector`.
- Commit theo dạng `[T30] Plug trained detector into CustomDetector`. PR nhỏ, mỗi PR một task; mô tả ghi task ID, nội dung, cách kiểm tra, có đổi contract không.
- Rebase lên `main` trước khi mở PR. **Không** force-push `main`. A0 merge khi CI xanh.

### 8.3 Handoff
Mỗi agent **chỉ ghi file của mình**, `project_docs/handoff/<AGENT_ID>.md`, gồm các mục: `Done`, `In progress`, `Blocked`, `Requests to others` (gắn `@A1`…), `Notes for consumers` (biến môi trường mới, thư viện mới, quyết định).

### 8.4 Thay đổi contract
1. Ghi yêu cầu vào handoff, gửi `@A0`, kèm lý do và đề xuất cụ thể.
2. A0 sửa trong **một PR riêng**:
   - REST: sửa `backend/app/schemas.py`, chạy `python -m backend.scripts.export_openapi` rồi `cd frontend && npm run gen:api`.
   - WebSocket: sửa `ws_messages.schema.json`, `frontend/src/api/types.ts` và mục 5 của file này.
3. Ưu tiên **thêm trường tùy chọn**; không đổi tên hay xóa trường đang dùng.

### 8.5 Quy tắc bắt buộc
- ❌ Không sửa ngoài vùng sở hữu; không sửa `README.md`, `run_*.py`, `la_light/env`, `la_light/llm` (trừ khi A0 đồng ý và ghi lý do).
- ❌ Không commit `.env`, `config.yaml`, API key, trọng số model (`*.pt`, `*.onnx`), video lớn, `results/`, `*.db`.
- ❌ Không viết tay kiểu dữ liệu REST ở frontend; không sửa tay `contracts/openapi.json` hay `schema.d.ts`.
- ❌ Không gọi SUMO/TraCI ngoài luồng của lần chạy.
- ✅ Tính năng mới phải chạy được ở chế độ mock và có test.
- ✅ Gặp chỗ mơ hồ thì chọn phương án đơn giản nhất phù hợp contract, rồi ghi lại vào handoff.
- ✅ Code và tên định danh viết bằng tiếng Anh; giao diện và tài liệu `project_docs/` viết bằng tiếng Việt.

---

## 9. Cài đặt và chạy
Tất cả lệnh chạy **từ thư mục gốc repo**. Đã kiểm chứng trên Windows 11, Python 3.11, Node 20.

### 9.1 Chế độ mock (không cần SUMO / LLM)
```bash
python -m venv .venv
.venv\Scripts\activate                     # Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements-dev.txt
copy .env.example .env                     # Linux/macOS: cp .env.example .env

# Terminal 1 — backend
uvicorn backend.app.main:app --reload --port 8000

# Terminal 2 — frontend (dev): http://localhost:5173  (proxy /api, /ws → :8000)
cd frontend && npm install && npm run dev
```
Hoặc build frontend một lần (`cd frontend && npm run build`), rồi mở thẳng http://localhost:8000 vì backend phục vụ luôn `frontend/dist`.
Đăng nhập: `admin` / `admin123`. Demo nhanh: [project_docs/user_manual.md](project_docs/user_manual.md) mục 3.1.

### 9.2 SUMO thật
```bash
pip install -r requirements-sim.txt                      # eclipse-sumo, libsumo, traci, TransSimHub
python -c "import sumo; print(sumo.SUMO_HOME)"           # → đặt SUMO_HOME trong .env hoặc biến môi trường
# .env: SIM_MODE=real   (controller "llm" cần thêm một cấu hình LLM trong trang Cấu hình LLM)
```

### 9.3 Docker
```bash
docker compose up --build                                # http://localhost:8000 (mock)
INSTALL_SUMO=true SIM_MODE=real docker compose up --build
```

### 9.4 CLI nghiên cứu gốc (vẫn chạy như cũ)
```bash
python run_maxpressure.py --scenario 4way --event-config scenarios/4way/events/special_vehicles_accident.yaml --num-seconds 300
python run_llm_tsc.py    --scenario 4way --event-config scenarios/4way/events/special_vehicles_accident.yaml
```

---

## 10. Kiểm thử và Definition of Done

```bash
ruff check la_light/service vision backend && ruff format --check la_light/service vision backend
python -m backend.scripts.export_openapi --check
pytest -m "not sumo and not llm"                          # 63 ca, ~35 s
pytest -m sumo                                            # 4 ca, cần SUMO + SUMO_HOME
cd frontend && npm run lint && npm test && npm run build
```
- Marker: `sumo` (cần SUMO), `llm` (cần API key thật), `model` (cần trọng số detector). CI chỉ chạy mock và SUMO.
- Test hợp đồng: mọi message WebSocket của `SimulationSession`, `MockSession` và backend đều được đối chiếu với `ws_messages.schema.json`.
- Kết quả gần nhất và lỗi đã sửa: [project_docs/test_plan.md](project_docs/test_plan.md).

**Definition of Done (mọi task):**
- [ ] Đạt mục tiêu của task, có test, CI xanh
- [ ] Chạy được ở chế độ mock
- [ ] Khớp contract, không đổi contract ngoài quy trình 8.4
- [ ] Không có bí mật hay file lớn trong commit
- [ ] Đã cập nhật handoff (`Done` + `Notes for consumers`)

---

## 11. Tài liệu nộp môn CNPM

| Tài liệu | File | TT |
|---|---|---|
| Đặc tả yêu cầu (SRS), use case chi tiết | [project_docs/SRS.md](project_docs/SRS.md) | ✅ |
| Sơ đồ use case | [diagrams/use_case.puml](project_docs/diagrams/use_case.puml) | ✅ |
| Kiến trúc + sơ đồ thành phần | [architecture.md](project_docs/architecture.md), [component.puml](project_docs/diagrams/component.puml) | ✅ |
| Sơ đồ lớp | [class.puml](project_docs/diagrams/class.puml) | ✅ |
| Sơ đồ tuần tự UC06 / UC08 / UC09 | [seq_start_run](project_docs/diagrams/seq_start_run.puml), [seq_live_monitor](project_docs/diagrams/seq_live_monitor.puml), [seq_override](project_docs/diagrams/seq_override.puml) | ✅ |
| ERD | [erd.puml](project_docs/diagrams/erd.puml) | ✅ |
| Thiết kế API | [contracts/openapi.json](contracts/openapi.json) (Swagger UI: http://localhost:8000/docs) | ✅ |
| Kế hoạch & báo cáo kiểm thử | [test_plan.md](project_docs/test_plan.md) | ✅ |
| Hướng dẫn sử dụng | [user_manual.md](project_docs/user_manual.md) | ✅ (thiếu ảnh chụp màn hình) |
| Kế hoạch dự án, phân công | Mục 6–7 của file này + handoff | ✅ |

Xuất sơ đồ PNG: extension *PlantUML* của VS Code, hoặc `java -jar plantuml.jar -tpng -charset UTF-8 project_docs/diagrams/*.puml`.

---

## 12. Rủi ro và lưu ý kỹ thuật

| Rủi ro | Cách xử lý |
|---|---|
| TraCI không an toàn khi dùng nhiều luồng | Mọi lời gọi SUMO chỉ chạy trong luồng `run-<id>`; mỗi lần chỉ một lần chạy |
| **Windows: `DLL load failed while importing _libsumo`** | Do `sqlite3.dll` của Python cũ hơn bản SUMO cần. Backend nạp `libsumo` trước SQLite khi `SIM_MODE=real` (`main.preload_libsumo`). Script tự viết cũng phải `import libsumo` trước khi dùng `sqlite3` |
| TSHub chạy SUMO với `--random` | Không so sánh chuỗi pha giữa hai lần chạy; muốn so sánh công bằng thì chạy nhiều lần rồi lấy trung bình |
| Mỗi quyết định LLM mất vài giây | Giao diện hiển thị độ trễ; mô phỏng không cần chạy theo thời gian thực |
| Hết hạn mức API / mất mạng | Tự chuyển Max-Pressure + cảnh báo `LLM_FALLBACK` |
| Model nhận diện chậm | Pipeline chỉ giữ khung mới nhất (bỏ khung cũ); trạng thái `degraded` khi FPS < 50% mục tiêu |
| Model phổ thông không phân biệt xe cứu thương | Xe ưu tiên lấy từ mô phỏng (giả định có V2X); nếu model của nhóm có nhãn `ambulance` thì nhãn này hiện trong `classes` |
| `sumo_screenshot` cần GUI | Bắt buộc `SIM_MODE=real` và `use_gui=true`; máy chủ không có màn hình thì dùng Xvfb hoặc `video_file` |
| ROI lệch khi đổi góc camera | ROI lưu chuẩn hóa 0..1; vẽ lại ở trang Camera |
| `?token=` trong URL ảnh | Chấp nhận được trong mạng nội bộ; triển khai công khai nên dùng cookie HttpOnly |
