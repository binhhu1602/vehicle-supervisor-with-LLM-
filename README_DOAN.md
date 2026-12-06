# SmartLight Control Center - Đồ án Công nghệ Phần mềm

**Ngôn ngữ:** Tiếng Việt | [English](README_DOAN.en.md)

> **Phần mềm điều khiển giao thông tích hợp camera và LLM.**
>
> Đây là nguồn sự thật duy nhất cho cả nhóm và các AI agent làm việc trên repo. Mọi agent phải đọc file này trước khi làm một task.
> README gốc ([README.md](README.md)) mô tả lõi nghiên cứu LA-Light: không sửa file đó.

**Trạng thái (06/12/2026):** hệ thống đã chạy được đầy đủ, gồm backend, frontend, camera, LLM, SUMO thật và tài liệu. Còn lại:
- **T30:** gắn model nhận diện xe của nhóm vào [vision/custom_detector.py](vision/custom_detector.py) (xem mục 6).
- **T46:** thực nghiệm với LLM thật (tùy chọn).

Chi tiết ở [project_docs/handoff/](project_docs/handoff/).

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
Đèn cố định và thuật toán cổ điển (Max-Pressure) xử lý kém các tình huống bất thường: xe cứu thương, tai nạn chặn làn, cảm biến hỏng. Lõi **LA-Light** có sẵn trong repo cho một LLM đóng vai "cảnh sát giao thông": LLM gọi công cụ để quan sát rồi chọn pha đèn kèm giải thích. Tuy nhiên lõi này chỉ có dòng lệnh; chưa có camera, giao diện hay hệ thống quản lý.

### 1.2 Sản phẩm
**SmartLight Control Center** là ứng dụng web cho trung tâm điều hành giao thông:
- **Giám sát trực tiếp** một nút giao: đèn, mật độ từng hướng, xe ưu tiên, sự cố, hình camera có khung nhận diện xe.
- **Điều khiển bằng LLM**, có giải thích cho từng quyết định. Khi LLM lỗi, hệ thống tự chuyển sang Max-Pressure. Người vận hành có thể **ép pha** khi cần.
- **Đếm xe bằng camera**, rồi đưa kết quả cho LLM như một nguồn quan sát. Bộ nhận diện có thể thay bằng model của nhóm.
- **Chạy kịch bản** có tai nạn, xe ưu tiên hoặc cảm biến hỏng, rồi **so sánh** LLM với Max-Pressure và đèn cố định.
- **Quản lý** người dùng (3 vai trò), camera và vùng ROI, cấu hình LLM, kịch bản sự kiện, lịch sử chạy.

### 1.3 Phạm vi

| Trong phạm vi | Ngoài phạm vi |
|---|---|
| Một nút giao mỗi lần chạy (`3way`, `4way`) | Điều phối nhiều nút giao |
| Ra quyết định trên mô phỏng SUMO (`SIM_MODE=real`) hoặc dữ liệu giả lập (`mock`) | Kết nối tủ điều khiển đèn thật |
| Camera: file video, RTSP, ảnh chụp SUMO-GUI, camera giả lập | Lắp đặt camera ngoài thực địa |
| Mỗi thời điểm chỉ một lần chạy hoạt động | Nhiều phiên song song |
| Bộ nhận diện xe dạng plugin (`mock` hoặc model của nhóm) | Huấn luyện model trong phần mềm |

---

## 2. Yêu cầu
Bản đầy đủ: [project_docs/SRS.md](project_docs/SRS.md).

**Tác nhân:**
- Người dùng: Admin, Operator (người vận hành), Viewer (người xem).
- Hệ thống ngoài: dịch vụ LLM, SUMO, Camera.

| ID | Use case | Actor |
|---|---|---|
| UC01 | Đăng nhập, đăng xuất | Tất cả |
| UC02 | Quản lý người dùng và phân quyền | Admin |
| UC03 | Quản lý cấu hình LLM, kiểm tra kết nối | Admin |
| UC04 | Quản lý camera, vẽ ROI, xem trước | Admin (xem trước: Operator) |
| UC05 | Quản lý kịch bản sự kiện | Operator |
| UC06 | Tạo và bắt đầu lần chạy | Operator |
| UC07 | Tạm dừng, tiếp tục, dừng lần chạy | Operator |
| UC08 | Giám sát trực tiếp | Viewer |
| UC09 | Can thiệp thủ công (ép pha trong N bước) | Operator |
| UC10 | Xem lịch sử, phát lại từng bước | Viewer |
| UC11 | So sánh lần chạy, xuất CSV/JSON | Viewer |

Yêu cầu chức năng FR01 đến FR13 và phi chức năng NFR01 đến NFR08, kèm ca kiểm thử tương ứng, nằm trong SRS mục 4 và 5. Yêu cầu quan trọng nhất khi làm việc đa agent là **NFR01**: mọi thứ phải chạy được ở chế độ mock, không cần SUMO, LLM hay GPU.

---

## 3. Kiến trúc
Bản đầy đủ: [project_docs/architecture.md](project_docs/architecture.md). Sơ đồ nằm trong [project_docs/diagrams/](project_docs/diagrams/).

Hệ thống gồm bốn tầng, gọi theo thứ tự từ trên xuống:

| Tầng | Thư mục | Vai trò | Giao tiếp với tầng trên |
|---|---|---|---|
| 1. Giao diện web | `frontend/` | React 18, Vite, TypeScript, Tailwind. Gồm các trang: Đăng nhập, Giám sát, Bản đồ, Lần chạy, Chi tiết và phát lại, So sánh, Camera và ROI, Kịch bản, Cấu hình LLM, Người dùng | Không có |
| 2. Backend | `backend/app/` | FastAPI chạy một tiến trình, gồm `api/`, `services/` (RunManager, CameraService, report), `models.py`, SQLite | REST `/api/*` (JWT); WebSocket `/ws/runs/{id}?token=`; ảnh MJPEG `/api/cameras/{id}/stream` |
| 3a. Lớp điều khiển | `la_light/service/` | SimulationSession và MockSession; bộ điều khiển llm, maxpressure, fixtime, manual; CameraAwareToolsAdapter (thêm tool `get_camera_observation`) | Chạy trong luồng worker do RunManager tạo |
| 3b. Camera | `vision/` | CameraPipeline gồm nguồn hình, bộ nhận diện (mock hoặc custom) và bộ đếm theo ROI | Mỗi camera một luồng riêng; lớp điều khiển đọc `latest_observation()` |
| 4. Lõi LA-Light | `la_light/env`, `la_light/llm` | TransSimHub + SUMO + sự kiện; agent ReAct + tools. **Có sẵn, không sửa** | Gọi LLM API tương thích OpenAI (GPT, DeepSeek, Gemini, Ollama...) |

### 3.1 Công nghệ

| Tầng | Công nghệ |
|---|---|
| Lõi mô phỏng | Python 3.10 trở lên, SUMO (wheel `eclipse-sumo`), TransSimHub |
| Camera | OpenCV (headless), shapely; bộ nhận diện dạng plugin |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, SQLite (WAL), python-jose (JWT), passlib/bcrypt, cryptography (Fernet), uvicorn |
| Frontend | React 18, Vite 5, TypeScript, TailwindCSS, React Router, TanStack Query, Recharts, `openapi-typescript` |
| Kiểm thử | pytest, pytest-cov, jsonschema, TestClient; Vitest, Testing Library; Playwright (e2e, chạy tay) |
| Chất lượng code | ruff (`ruff.toml`), ESLint, `tsc` |
| Triển khai | `Dockerfile` (một container chứa API và frontend đã build), `docker-compose.yml`, CI GitHub Actions |

### 3.2 Quyết định thiết kế
1. **Không sửa lõi.** `la_light/service` bọc vòng lặp của `run_llm_tsc.py` và giữ đúng thủ tục ra quyết định: hỏi agent, nếu trả sai định dạng thì nhắc lại một lần, vẫn sai thì dùng Max-Pressure. Các CLI `run_*.py` giữ nguyên.
2. **Mock trước.** `MockSession`, `MockDetector` và camera giả lập dùng cấu trúc nút giao lấy từ mạng SUMO thật. Nhờ vậy frontend và backend làm được mà không cần SUMO.
3. **OpenAPI sinh từ code.** Chuỗi sinh là `backend/app/schemas.py`, ra `contracts/openapi.json`, rồi ra `frontend/src/api/schema.d.ts`. CI kiểm tra ba file không lệch nhau. WebSocket dùng JSON Schema viết tay, có test đối chiếu.
4. **TraCI chỉ chạy trong luồng của lần chạy.** Lệnh điều khiển đi qua `SessionControl` (Event và Lock). Camera `sumo_screenshot` chụp ảnh trong `after_step_hook`.
5. **Camera là một nguồn quan sát.**
   - Chế độ `camera`: độ chiếm dụng và Max-Pressure tính từ camera.
   - Chế độ `fused`: độ chiếm dụng lấy từ cảm biến; camera bổ sung qua `snapshot.camera` và tool `get_camera_observation`.

---

## 4. Cấu trúc thư mục và quyền sở hữu

> **Quy tắc vàng:** mỗi agent chỉ sửa file trong vùng mình sở hữu. Cần sửa vùng khác thì ghi yêu cầu vào handoff (mục 8.3).

```
LLM-Assisted-Light/
  README.md                        README nghiên cứu gốc, KHÔNG sửa
  README_DOAN.md                   A0, bản tiếng Việt (file này)
  README_DOAN.en.md                A0, bản tiếng Anh
  AGENTS.md, CLAUDE.md             A0
  contracts/                       A0
    openapi.json                   SINH TỪ CODE: python -m backend.scripts.export_openapi
    ws_messages.schema.json        viết tay: message WebSocket
  la_light/                        lõi có sẵn, A1 (không đổi hành vi)
    service/                       A1
      config.py                    RunConfig, LLMSettings, RunSummary
      session.py                   SimulationSession, SessionControl, AlertTracker
      controllers.py               LLM, MaxPressure, FixTime, Manual
      camera_provider.py           CameraAwareToolsAdapter, prompt cho camera
      messages.py                  dựng message WebSocket, max_pressure()
      mock_session.py              MockSession, MOCK_LAYOUTS (lấy từ mạng thật)
      tests/
  vision/                          A2
    types.py                       Detection, RoiConfig, CameraConfig
    detector.py                    VehicleDetector (interface), MockDetector, load_detector()
    custom_detector.py             CHỖ GẮN MODEL CỦA NHÓM (T30)
    sources.py                     VideoFile, Rtsp, SumoScreenshot, Push, MockFrameSource
    counter.py                     LaneCounter: từ ROI ra số xe và occupancy_est
    pipeline.py                    CameraPipeline: luồng nền, ảnh JPEG có chú thích
    check_detector.py              python -m vision.check_detector <ảnh hoặc video>
    tests/
  backend/                         A3
    requirements.txt, requirements-dev.txt
    app/
      main.py                      create_app(); chạy bằng uvicorn backend.app.main:app
      config.py, db.py, models.py, schemas.py, security.py, deps.py, errors.py
      api/                         auth, users, llm_profiles, cameras, locations, scenarios, runs, ws
      services/                    run_manager.py, camera_service.py, report_service.py
    scripts/export_openapi.py
    tests/
  frontend/                        A4
    src/api/                       client.ts, types.ts, schema.d.ts (SINH: npm run gen:api)
    src/auth, components, hooks, pages, utils, test
    package.json
  project_docs/                    A5 (thư mục docs/ bị .gitignore nên dùng thư mục này)
    SRS.md, architecture.md, test_plan.md, user_manual.md
    diagrams/*.puml
    handoff/A0.md ... A5.md        MỌI agent: mỗi agent một file
  scenarios/                       có sẵn, A1 (file sự kiện mới có thể tạo từ giao diện)
  Dockerfile, docker-compose.yml, .dockerignore, .env.example, requirements-sim.txt
  pytest.ini, ruff.toml, .github/workflows/ci.yml        A0
  run_*.py, analyze_tsc_results.py                       có sẵn, KHÔNG sửa
```

---

## 5. Hợp đồng giao tiếp (Contracts)

> Mọi agent viết code đúng theo contract. Muốn đổi contract thì đi qua A0 (mục 8.4).
> - **REST:** nguồn sự thật là `backend/app/schemas.py`; file [contracts/openapi.json](contracts/openapi.json) được sinh ra từ đó.
> - **WebSocket:** [contracts/ws_messages.schema.json](contracts/ws_messages.schema.json).

### 5.1 Quy ước chung
- `movement_id` có dạng `<edge>--<l|s|r>` (rẽ trái, đi thẳng, rẽ phải). Ví dụ: `E0--s`, `-E1--l`.
- `phase_id` là số nguyên từ 0 (chỉ số pha xanh).
- `sim_time` tính bằng giây mô phỏng. Thời gian thực dùng chuẩn ISO 8601 UTC.
- Độ chiếm dụng (occupancy) tính bằng %, từ 0 đến 100. **`null` nghĩa là không có dữ liệu**, không phải bằng 0.
- ID có tiền tố: `run_`, `cam_`, `usr_`, `llm_`.
- Lỗi REST luôn có dạng `{"error": {"code": "RUN_ALREADY_ACTIVE", "message": "...", "details": {}}}`.

### 5.2 Python: lớp điều khiển (A1 cung cấp cho A3)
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
    num_seconds: int | None = None              # None: chạy đến khi hết xe và hết sự kiện
    use_gui: bool = False
    output_dir: str = "results"                 # tripinfo ghi vào <output_dir>/<run_id>/
    tls_id: str = "J1"
    fixtime_green_seconds: int = 20
    camera_observation_provider: Callable[[], dict | None] | None = None   # trả về CameraObservation
    after_step_hook: Callable[[Any], None] | None = None                    # (traci_conn), chạy trong luồng mô phỏng

# la_light/service/session.py  (MockSession có cùng interface)
class SimulationSession:
    def __init__(self, config: RunConfig, on_event: Callable[[dict], None], env_factory=None, controller=None): ...
    def run(self) -> RunSummary: ...            # CHẶN: gọi trong worker thread
    # an toàn khi gọi từ luồng khác:
    def pause(self); def resume(self); def stop(self)
    def override_phase(self, phase_id: int, hold_steps: int, user_id: str); def clear_override(self)
```
- `on_event(msg)` nhận message hoàn chỉnh theo mục 5.5: `{type, run_id, ts, data}`.
- `RunSummary.metrics` là kết quả của `analyze_tsc_results.summarize_tripinfo`, dạng `{all, regular, special, ...}`. Ở chế độ mock đây là số liệu giả, có thêm `"mock": true`.

### 5.3 Python: camera (A2 cung cấp cho A1 và A3)
```python
# vision/detector.py: PLUGIN. Model của nhóm chỉ cần đúng interface này.
class VehicleDetector(Protocol):
    def detect(self, frame: np.ndarray) -> list[Detection]: ...   # frame BGR uint8, toạ độ pixel

@dataclass(frozen=True)
class Detection: x1: float; y1: float; x2: float; y2: float; label: str = "car"; confidence: float = 1.0; track_id: int | None = None

# vision/types.py
@dataclass
class CameraConfig:
    camera_id: str
    source_type: Literal["video_file", "rtsp", "sumo_screenshot", "mock"]
    uri: str = ""                      # file, URL RTSP, view id SUMO, hoặc "3way"/"4way" (mock)
    rois: list[RoiConfig] = []         # RoiConfig(movement_id, polygon=[(x, y), ...]) chuẩn hóa 0..1
    detector: Literal["mock", "custom"] = "mock"
    detector_options: dict = {}        # truyền vào constructor của bộ nhận diện (vd. model_path)
    target_fps: float = 5.0
    confidence: float = 0.35
    anchor: Literal["bottom_center", "center"] = "bottom_center"   # điểm quyết định xe thuộc ROI nào
    stale_seconds: float = 3.0         # quá lâu không có khung hình thì chuyển "offline"

class CameraPipeline:
    def start(self); def stop(self)
    def latest_observation(self) -> dict      # CameraObservation (mục 5.4)
    def latest_jpeg(self, annotated=True) -> bytes | None
    def push_frame(self, frame)               # chỉ dùng cho nguồn sumo_screenshot
```

### 5.4 Đối tượng dữ liệu (JSON)

**CameraObservation**
```json
{"camera_id": "cam_01", "captured_at": "2026-12-06T08:00:00.000Z", "status": "ok", "fps": 4.8, "total_detections": 17,
 "movements": {"E0--s": {"vehicle_count": 5, "occupancy_est": 32.5, "classes": {"car": 3, "motorcycle": 2}}}}
```
- `status` nhận một trong ba giá trị `ok`, `degraded`, `offline`.
- Khi `offline`, `movements` là `{}` (có thể kèm `error`). LLM phải coi đây là thiếu dữ liệu.
- `occupancy_est` = diện tích phần giao giữa các hộp xe và ROI, chia cho diện tích ROI, nhân 100.

**IntersectionState** (message `step.state`)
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

**Decision** (message `step.decision`)
```json
{"step": 12, "sim_time": 60.0, "phase_id": 1, "source": "llm",
 "explanation": "Ambulance on E0--l 85 m away; phase 1 serves it.",
 "mp_phase_id": 0, "matches_mp": false,
 "tool_calls": [{"name": "get_emergency_vehicles", "arguments": {}, "success": true, "latency_ms": 3.1}],
 "llm_latency_ms": 2310.4, "decision_latency_ms": 2318.0, "override": null}
```
- `source` nhận một trong các giá trị `llm`, `traditional_fallback`, `maxpressure`, `fixtime`, `manual`, `manual_override`.
- Khi đang ép pha: `override = {"user_id", "remaining_steps"}`.

### 5.5 WebSocket `/ws/runs/{run_id}?token=<jwt>`
Mọi message có dạng `{"type", "run_id", "ts", "data"}`. Ngay sau khi kết nối, server gửi:
- `run.status` và `run.static`;
- bước gần nhất (`step.state`, `step.decision`);
- `run.summary`, nếu lần chạy đã kết thúc.

| `type` | `data` | Khi nào |
|---|---|---|
| `run.status` | `{status, error}`; `status` là `queued`, `running`, `paused`, `stopping`, `finished`, `stopped` hoặc `failed` | Khi trạng thái đổi |
| `run.static` | `{scenario, controller, observation_source, phase_count, phase_movements, permissive_movements, movements, layout, control_constraints}` | Một lần lúc bắt đầu |
| `step.state` | IntersectionState | Mỗi bước, trước quyết định |
| `step.decision` | Decision | Mỗi bước |
| `event.alert` | `{level, code, message, details}`; `level` là `info`, `warning` hoặc `error`; `code` là `EMERGENCY_APPROACHING`, `ACCIDENT`, `SENSOR_FAILURE`, `CAMERA_OFFLINE`, `LLM_FALLBACK` hoặc `OVERRIDE` | Khi tình huống bắt đầu (không lặp lại) |
| `run.summary` | RunSummary kèm `metrics` | Khi kết thúc |

- Client gửi `{"type":"ping"}` thì server trả `{"type":"pong"}`.
- Mã đóng kết nối: `4401` (token sai), `4404` (không có lần chạy).
- **Lệnh điều khiển đi qua REST**, không qua WebSocket.

### 5.6 REST API
Tiền tố `/api`. Xác thực bằng JWT Bearer; riêng thẻ `<img>` và link tải file thì truyền `?token=`.

| Method | Path | Quyền | Mô tả |
|---|---|---|---|
| GET | `/health` | công khai | `{status, version, sim_mode, active_run_id}` |
| POST | `/auth/login` | công khai | Nhận `{username, password}`, trả `{access_token, user}` |
| GET | `/auth/me` | mọi người | Người dùng hiện tại |
| GET, POST | `/users` | admin | Danh sách, tạo người dùng |
| PATCH | `/users/{id}` | admin | `{password?, role?, is_active?}`; không tự hạ quyền của mình |
| DELETE | `/users/{id}` | admin | Khóa tài khoản (không xóa) |
| GET | `/llm-profiles` | operator, admin | Không bao giờ trả `api_key`; có `api_key_hint` |
| POST, PATCH, DELETE | `/llm-profiles[/{id}]` | admin | Tạo, sửa, xóa cấu hình LLM |
| POST | `/llm-profiles/{id}/test` | admin | Trả `{ok, latency_ms, message}` |
| GET | `/cameras`, `/cameras/{id}` | mọi người | Kèm `rois`, `preview_running` |
| POST, PATCH, DELETE | `/cameras[/{id}]` | admin | Camera `mock` với `rois=null` sẽ có ROI mặc định; PATCH `rois` thay toàn bộ |
| POST | `/cameras/{id}/preview/start`, `/stop` | operator, admin | Bật, tắt xem trước |
| GET | `/cameras/{id}/observation` | mọi người | CameraObservation |
| GET | `/cameras/{id}/snapshot.jpg?annotated=` | mọi người | Trả 409 `NO_FRAME` nếu camera chưa chạy |
| GET | `/cameras/{id}/stream?annotated=` | mọi người | Luồng MJPEG |
| GET | `/locations`, `/locations/{id}` | mọi người | Địa điểm trên bản đồ: `{name, address, latitude, longitude, scenario, camera_id}` kèm `camera_name`, `camera_running`, `active_run_id`, `active_run_status` (lần chạy đang hoạt động dùng camera của địa điểm) |
| POST, PATCH, DELETE | `/locations[/{id}]` | admin | Camera phải cùng `scenario` (400 `CAMERA_SCENARIO_MISMATCH`); PATCH `camera_id: null` để bỏ gắn camera |
| GET | `/scenarios` | mọi người | `{name, movements, phase_movements, edges, event_configs[]}` |
| GET | `/scenarios/{s}/events/{name}` | mọi người | `{name, path, content, yaml}` |
| POST | `/scenarios/{s}/events` | operator, admin | `{name, special_vehicles[], accidents[], sensor_failures[]}` |
| POST | `/runs` | operator, admin | Nhận RunCreate, trả 201; trả 409 nếu đang có lần chạy khác |
| GET | `/runs?status=a,b&scenario=&controller=&limit=&offset=` | mọi người | `{items, total}` |
| GET | `/runs/compare?ids=a,b` | mọi người | `{rows: CompareRow[]}` |
| GET | `/runs/{id}` | mọi người | Kèm `static_info`, `summary` |
| GET | `/runs/{id}/steps?from_step=&limit=&include_state=` | mọi người | Các bước đã lưu |
| GET | `/runs/{id}/overrides` | mọi người | Nhật ký can thiệp |
| GET | `/runs/{id}/export?format=csv` hoặc `json` | mọi người | Xuất file |
| POST | `/runs/{id}/pause`, `/resume`, `/stop` | operator, admin | Trả 409 `RUN_NOT_ACTIVE` nếu lần chạy không hoạt động |
| POST, DELETE | `/runs/{id}/override` | operator, admin | `{phase_id, hold_steps}` (1 đến 100); ghi `override_logs` |

**RunCreate:**
```json
{"scenario": "4way", "event_config": "scenarios/4way/events/special_vehicles_accident.yaml",
 "controller": "llm", "observation_source": "fused", "llm_profile_id": "llm_xxx", "camera_id": "cam_xxx",
 "num_seconds": 600, "use_gui": false, "fixtime_green_seconds": 20}
```
`event_config` nhận đường dẫn đầy đủ, `tên.yaml` hoặc chỉ `tên`, nhưng file phải nằm trong `scenarios/<scenario>/events/`.

### 5.7 Cơ sở dữ liệu
Gồm các bảng:
- `users`, `llm_profiles`, `cameras`, `camera_rois`, `locations`, `runs`, `override_logs`;
- `run_steps`: lưu state và decision dạng JSON, duy nhất theo cặp `(run_id, step)`.

Chi tiết ở [backend/app/models.py](backend/app/models.py), sơ đồ ở [project_docs/diagrams/erd.puml](project_docs/diagrams/erd.puml).

---

## 6. Vai trò các agent
Mỗi vai trò có thể là một AI agent hoặc một thành viên trong nhóm. Một người có thể đảm nhận nhiều vai.

| Agent | Sở hữu | Trách nhiệm |
|---|---|---|
| **A0** Lead / Integrator | `README_DOAN.md`, `README_DOAN.en.md`, `AGENTS.md`, `CLAUDE.md`, `contracts/`, Docker, `.env.example`, `.github/`, `.gitignore`, `pytest.ini`, `ruff.toml` | Contract, CI, review và merge, xử lý xung đột, kiểm thử tích hợp |
| **A1** Core / Simulation | `la_light/**`, `scenarios/**` (không sửa `run_*.py`, `analyze_tsc_results.py`) | Session, bộ điều khiển, mock, camera cho LLM. Không đổi hành vi của `la_light/env`, `la_light/llm` |
| **A2** Vision | `vision/**` | Nguồn hình, bộ nhận diện, ROI, pipeline. **T30: gắn model của nhóm vào `vision/custom_detector.py`** |
| **A3** Backend | `backend/**` | API, cơ sở dữ liệu, xác thực, RunManager, CameraService, báo cáo |
| **A4** Frontend | `frontend/**` | Giao diện. Kiểu REST phải **sinh** từ `contracts/openapi.json`, không tự định nghĩa lại |
| **A5** QA / Docs | `project_docs/**` (trừ handoff của agent khác), e2e | SRS, UML, kế hoạch kiểm thử, hướng dẫn sử dụng; kiểm tra code khớp contract |

### Hướng dẫn riêng cho T30 (A2): gắn model nhận diện xe
1. Chỉ sửa [vision/custom_detector.py](vision/custom_detector.py):
   - Trong `__init__(model_path, confidence, **options)`, load model.
   - Trong `detect(frame)`, trả về `list[Detection]` với toạ độ pixel.
   - Có ví dụ ở [project_docs/user_manual.md](project_docs/user_manual.md) mục 4.
2. Đặt trọng số trong `models/` (đã bị .gitignore bỏ qua) và khai báo `VISION_MODEL_PATH` trong `.env`. Nếu model cần thư viện riêng (ví dụ `ultralytics`), thêm vào `backend/requirements.txt` và ghi lại trong handoff A2.
3. Kiểm tra:
   - Chạy `python -m vision.check_detector anh.jpg`.
   - Trên giao diện: vào trang Camera, chọn bộ nhận diện `custom`, bấm Xem trước.
4. Thêm test vào `vision/tests/` với một ảnh mẫu nhỏ. Đánh dấu `@pytest.mark.model` nếu test cần trọng số (CI sẽ bỏ qua).

---

## 7. Bảng task
Trạng thái chi tiết ở [project_docs/handoff/](project_docs/handoff/).

| ID | Owner | Task | Trạng thái |
|---|---|---|---|
| T01 | A0 | Contracts (`ws_messages.schema.json`, `openapi.json` sinh từ code) | Xong |
| T02 | A0 | Khung repo, `.env.example`, Docker | Xong |
| T03 | A0 | CI (python, sumo, frontend) | Xong |
| T04 | A5 | SRS, sơ đồ use case | Xong |
| T10 | A1 | `MockSession` đúng contract | Xong |
| T11 | A3 | FastAPI, cơ sở dữ liệu, models | Xong |
| T12 | A3 | JWT, 3 vai trò, tạo sẵn tài khoản admin | Xong |
| T13 | A3 | RunManager, `/runs`, WebSocket | Xong |
| T14 | A4 | Khung frontend, client sinh từ OpenAPI, trang Đăng nhập | Xong |
| T15 | A4 | Trang Giám sát trực tiếp | Xong |
| T16 | A2 | Camera và bộ nhận diện giả lập, LaneCounter | Xong |
| T20 | A1 | `SimulationSession` và các bộ điều khiển | Xong |
| T21 | A1 | Viết lại `run_*.py` để dùng session | Không làm: giữ nguyên CLI để không đụng code nghiên cứu (NFR06) |
| T22 | A1 | Tạm dừng, tiếp tục, dừng, ép pha an toàn luồng | Xong |
| T23 | A3 | `SIM_MODE=real`, lưu từng bước, `/steps` | Xong |
| T24 | A3 | Cấu hình LLM (mã hóa key), kiểm tra kết nối, API kịch bản và sự kiện | Xong |
| T25 | A4 | Trang Lần chạy, Chi tiết và phát lại, Cấu hình LLM, Người dùng, Kịch bản | Xong |
| T26 | A4 | Ép pha, cảnh báo | Xong |
| **T30** | **A2 (nhóm)** | **Gắn model nhận diện xe đã train vào `vision/custom_detector.py`** | **Còn lại** |
| T31 | A2 | Nguồn video, RTSP, SUMO; CameraPipeline | Xong |
| T32 | A2 | Ước lượng `occupancy_est` | Xong |
| T33 | A1 | Đưa camera vào LLM (`camera`, `fused`, tool mới) | Xong |
| T34 | A3 | `/cameras`, ROI, xem trước, MJPEG | Xong |
| T35 | A4 | Trang Camera, vẽ ROI | Xong |
| T40 | A3 | So sánh, xuất CSV/JSON | Xong |
| T41 | A4 | Trang So sánh | Xong |
| T42 | A5 | UML (lớp, tuần tự, ERD, thành phần) | Xong (file `.puml`; còn xuất PNG) |
| T43 | A5 | Kế hoạch và báo cáo kiểm thử | Xong |
| T44 | A5 | Hướng dẫn sử dụng | Xong (còn chèn ảnh chụp màn hình) |
| T45 | A0 | Kiểm thử tích hợp cuối | Xong (Docker chưa build thử) |
| T46 | A1 | Thực nghiệm LLM thật so với MP và FixTime (có và không có camera) | Còn lại, tùy chọn; cần API key |
| T47 | A3, A4 | Bản đồ giao thông: địa điểm (`/locations`), trang Bản đồ (Leaflet + OpenStreetMap), tạo lần chạy từ địa điểm | Xong |

---

## 8. Quy trình làm việc đa agent

### 8.1 Trước khi bắt đầu một task
1. `git pull` trên nhánh `main`. Đọc lại các mục liên quan của file này và thư mục `contracts/`.
2. Đọc `project_docs/handoff/*.md` của các agent mà task của bạn phụ thuộc.
3. Ghi vào handoff của mình, ví dụ: `In progress: T30`.

### 8.2 Git
- Mỗi task một nhánh, đặt tên `agent/<AGENT_ID>/<TASK_ID>-<slug>`. Ví dụ: `agent/A2/T30-custom-detector`.
- Commit theo dạng `[T30] Plug trained detector into CustomDetector`.
- PR nhỏ, mỗi PR một task. Mô tả PR ghi: task ID, nội dung, cách kiểm tra, có đổi contract hay không.
- Rebase lên `main` trước khi mở PR. **Không** force-push lên `main`. A0 merge khi CI xanh.

### 8.3 Handoff
Mỗi agent **chỉ ghi vào file của mình**: `project_docs/handoff/<AGENT_ID>.md`. File gồm các mục:
- `Done`
- `In progress`
- `Blocked`
- `Requests to others` (gắn tên agent, ví dụ `@A1`)
- `Notes for consumers`: biến môi trường mới, thư viện mới, quyết định đã chọn.

### 8.4 Thay đổi contract
1. Ghi yêu cầu vào handoff, gửi `@A0`, kèm lý do và đề xuất cụ thể.
2. A0 sửa trong **một PR riêng**:
   - REST: sửa `backend/app/schemas.py`, chạy `python -m backend.scripts.export_openapi`, rồi `cd frontend && npm run gen:api`.
   - WebSocket: sửa `ws_messages.schema.json`, `frontend/src/api/types.ts` và mục 5 của file này.
3. Ưu tiên **thêm trường tùy chọn**. Không đổi tên hay xóa trường đang dùng.

### 8.5 Quy tắc bắt buộc
**Không được:**
- Sửa ngoài vùng sở hữu.
- Sửa `README.md`, `run_*.py`, `la_light/env`, `la_light/llm` (trừ khi A0 đồng ý và ghi lại lý do).
- Commit `.env`, `config.yaml`, API key, trọng số model (`*.pt`, `*.onnx`), video lớn, `results/`, `*.db`.
- Viết tay kiểu dữ liệu REST ở frontend, hoặc sửa tay `contracts/openapi.json` và `schema.d.ts`.
- Gọi SUMO hoặc TraCI ngoài luồng của lần chạy.

**Bắt buộc:**
- Tính năng mới phải chạy được ở chế độ mock và có test.
- Gặp chỗ mơ hồ thì chọn phương án đơn giản nhất phù hợp contract, rồi ghi quyết định vào handoff.
- Code và tên định danh viết bằng tiếng Anh. Giao diện và tài liệu trong `project_docs/` viết bằng tiếng Việt.

---

## 9. Cài đặt và chạy
Mọi lệnh chạy từ thư mục gốc repo. Đã kiểm chứng trên Windows 11, Python 3.11, Node 20.

### 9.1 Chế độ mock (không cần SUMO hay LLM)
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --port 8000
```
Mở http://localhost:8000 và đăng nhập bằng `admin` / `admin123`. Backend phục vụ luôn giao diện đã build sẵn trong `frontend/dist`.

Khi sửa giao diện thì cần Node.js 20. Chạy dev server ở http://localhost:5173 (tự chuyển `/api` và `/ws` sang cổng 8000):
```powershell
cd frontend
npm install
npm run dev        # hoặc npm run build để cập nhật frontend/dist
```
Kịch bản demo nhanh: [project_docs/user_manual.md](project_docs/user_manual.md) mục 3.1.

### 9.2 SUMO thật
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-sim.txt
.\.venv\Scripts\python.exe -c "import sumo; print(sumo.SUMO_HOME)"
```
Sau đó, trong file `.env`:
- đặt `SIM_MODE=real`;
- thêm dòng `SUMO_HOME=<đường dẫn vừa in ra>`.

Với bộ điều khiển `llm`, cần tạo thêm một cấu hình LLM trong trang Cấu hình LLM. Với Gemini, Base URL là `https://generativelanguage.googleapis.com/v1beta/openai/`.

### 9.3 Docker
```bash
docker compose up --build                                # http://localhost:8000, chế độ mock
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
pytest -m "not sumo and not llm"                          # 63 ca, khoảng 35 giây
pytest -m sumo                                            # 4 ca, cần SUMO và SUMO_HOME
cd frontend && npm run lint && npm test && npm run build
```
- **Marker:** `sumo` (cần SUMO), `llm` (cần API key thật), `model` (cần trọng số bộ nhận diện). CI chỉ chạy các test mock và SUMO.
- **Test hợp đồng:** mọi message WebSocket của `SimulationSession`, `MockSession` và backend đều được đối chiếu với `ws_messages.schema.json`.
- **Kết quả gần nhất và các lỗi đã sửa:** [project_docs/test_plan.md](project_docs/test_plan.md).

**Definition of Done, áp dụng cho mọi task:**
1. Đạt mục tiêu của task, có test, CI xanh.
2. Chạy được ở chế độ mock.
3. Khớp contract; không đổi contract ngoài quy trình ở mục 8.4.
4. Không có bí mật hay file lớn trong commit.
5. Đã cập nhật handoff (`Done` và `Notes for consumers`).

---

## 11. Tài liệu nộp môn CNPM

| Tài liệu | File | Trạng thái |
|---|---|---|
| Đặc tả yêu cầu (SRS), use case chi tiết | [project_docs/SRS.md](project_docs/SRS.md) | Xong |
| Sơ đồ use case | [diagrams/use_case.puml](project_docs/diagrams/use_case.puml) | Xong |
| Kiến trúc, sơ đồ thành phần | [architecture.md](project_docs/architecture.md), [component.puml](project_docs/diagrams/component.puml) | Xong |
| Sơ đồ lớp | [class.puml](project_docs/diagrams/class.puml) | Xong |
| Sơ đồ tuần tự UC06, UC08, UC09 | [seq_start_run](project_docs/diagrams/seq_start_run.puml), [seq_live_monitor](project_docs/diagrams/seq_live_monitor.puml), [seq_override](project_docs/diagrams/seq_override.puml) | Xong |
| ERD | [erd.puml](project_docs/diagrams/erd.puml) | Xong |
| Thiết kế API | [contracts/openapi.json](contracts/openapi.json); Swagger UI ở http://localhost:8000/docs | Xong |
| Kế hoạch và báo cáo kiểm thử | [test_plan.md](project_docs/test_plan.md) | Xong |
| Hướng dẫn sử dụng | [user_manual.md](project_docs/user_manual.md) | Xong (còn thiếu ảnh chụp màn hình) |
| Kế hoạch dự án, phân công | Mục 6 và 7 của file này, cùng các file handoff | Xong |

Xuất sơ đồ sang PNG: dùng extension PlantUML của VS Code, hoặc chạy `java -jar plantuml.jar -tpng -charset UTF-8 project_docs/diagrams/*.puml`.

---

## 12. Rủi ro và lưu ý kỹ thuật

| Rủi ro | Cách xử lý |
|---|---|
| TraCI không an toàn khi dùng nhiều luồng | Mọi lời gọi SUMO chỉ chạy trong luồng `run-<id>`; mỗi thời điểm chỉ một lần chạy |
| Windows báo `DLL load failed while importing _libsumo` | `sqlite3.dll` của Python cũ hơn bản SUMO cần. Khi `SIM_MODE=real`, backend nạp `libsumo` trước SQLite (`main.preload_libsumo`). Script tự viết cũng phải `import libsumo` trước khi dùng `sqlite3` |
| TSHub chạy SUMO với tùy chọn `--random` | Không so sánh chuỗi pha giữa hai lần chạy. Muốn so sánh công bằng thì chạy nhiều lần rồi lấy trung bình |
| Mỗi quyết định LLM mất vài giây | Giao diện hiển thị độ trễ; mô phỏng không cần chạy theo thời gian thực |
| Hết hạn mức API (ví dụ Gemini miễn phí) hoặc mất mạng | Tự chuyển sang Max-Pressure và phát cảnh báo `LLM_FALLBACK`. Nên chọn model Flash-Lite, giảm số vòng gọi tool, chạy ngắn |
| Model nhận diện chạy chậm | Pipeline chỉ giữ khung hình mới nhất. Trạng thái chuyển `degraded` khi FPS thấp hơn 50% mục tiêu |
| Model phổ thông không phân biệt được xe cứu thương | Xe ưu tiên lấy từ mô phỏng (giả định có V2X). Nếu model của nhóm có nhãn `ambulance`, nhãn này sẽ hiện trong `classes` |
| Video ngoài đời khác nút giao trong SUMO | Khi demo nên dùng nguồn quan sát `fused`. Chế độ `camera` chỉ để minh họa pipeline |
| Camera `sumo_screenshot` cần giao diện đồ họa | Bắt buộc `SIM_MODE=real` và `use_gui=true`. Máy chủ không có màn hình thì dùng Xvfb hoặc `video_file` |
| ROI bị lệch khi đổi góc camera | ROI lưu toạ độ chuẩn hóa 0..1; vẽ lại ở trang Camera |
| Token nằm trong URL ảnh (`?token=`) | Chấp nhận được trong mạng nội bộ. Triển khai công khai nên dùng cookie HttpOnly |
