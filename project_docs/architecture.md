# Kiến trúc hệ thống

Sơ đồ: [thành phần](diagrams/component.puml) · [lớp](diagrams/class.puml) · [ERD](diagrams/erd.puml) · tuần tự [UC06](diagrams/seq_start_run.puml), [UC08](diagrams/seq_live_monitor.puml), [UC09](diagrams/seq_override.puml)

## 1. Các tầng

```
Trình duyệt (React SPA)
   │  REST /api/* (JWT)     WebSocket /ws/runs/{id}     MJPEG /api/cameras/{id}/stream
   ▼
backend/app (FastAPI, 1 tiến trình)
   api/ → services/ (RunManager, CameraService, report) → models (SQLAlchemy) → SQLite
   │ worker thread (1 lần chạy)          │ thread mỗi camera
   ▼                                     ▼
la_light/service                      vision/
   SimulationSession | MockSession       CameraPipeline: FrameSource → VehicleDetector → LaneCounter
   Controllers (LLM/MP/FixTime/Manual)   (detector "custom" = model của nhóm)
   CameraAwareToolsAdapter
   ▼
la_light (lõi LA-Light có sẵn, không sửa)
   env/ (TransSimHub + SUMO + sự kiện)   llm/ (ReAct agent, tools, prompts)
```

| Thư mục | Trách nhiệm | Phụ thuộc |
|---|---|---|
| `la_light/env`, `la_light/llm` | Lõi nghiên cứu: môi trường SUMO, sự kiện, agent LLM | TSHub, SUMO, openai |
| `la_light/service` | Biến vòng lặp CLI thành **phiên điều khiển được**: pause/stop/override, phát sự kiện, cảnh báo, camera cho LLM | lõi |
| `vision` | Pipeline camera độc lập, không biết gì về backend | OpenCV, shapely |
| `backend/app` | API, xác thực, lưu trữ, điều phối luồng, phát WebSocket | service, vision |
| `frontend` | Giao diện; kiểu dữ liệu sinh từ `contracts/openapi.json` | REST, WS |
| `contracts` | `openapi.json` (sinh từ backend) và `ws_messages.schema.json` (viết tay) | — |

## 2. Mô hình luồng (threading)

| Luồng | Việc | Chia sẻ dữ liệu qua |
|---|---|---|
| asyncio loop (uvicorn) | HTTP, WebSocket | `RunManager.subscribers` (chỉ loop truy cập) |
| `run-<id>` (1 luồng) | `session.run()`: **mọi** lời gọi SUMO/TraCI/libsumo, gọi LLM | `on_event` → ghi DB (session riêng) → `loop.call_soon_threadsafe` |
| `camera-<id>` (mỗi camera) | đọc khung hình, nhận diện, đếm, mã hóa JPEG | `CameraPipeline` giữ kết quả mới nhất dưới khóa |
| luồng HTTP gọi điều khiển | pause/stop/override | `SessionControl` (Event + Lock) |

Quy tắc: không luồng nào ngoài `run-<id>` được chạm vào SUMO. Camera `sumo_screenshot` vì vậy chụp ảnh trong `after_step_hook` của luồng mô phỏng, rồi đẩy ảnh sang luồng camera.

## 3. Luồng dữ liệu một bước quyết định

1. `SimulationSession` lấy `camera.latest_observation()` (nếu có).
2. `build_state()` tạo `IntersectionState` → phát `step.state`; `AlertTracker` so với bước trước → phát `event.alert` khi có thay đổi.
3. Nếu có lệnh ép pha thì dùng pha đó; ngược lại `controller.decide()`:
   - **LLM:** snapshot (occupancy, sự kiện, lời khuyên MP) → agent ReAct gọi tool → JSON `{decision, explanation}`. Sai định dạng → nhắc lại một lần → vẫn sai thì dùng MP.
   - **Camera mode:** occupancy và MP tính từ camera; **fused:** occupancy từ cảm biến, camera là thông tin bổ sung.
4. Phát `step.decision` → `RunManager` ghi `run_steps` → `env.step(phase)`.
5. Kết thúc: đọc `tripinfo.xml` bằng `analyze_tsc_results.summarize_tripinfo` → `run.summary`.

## 4. Quyết định thiết kế

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Không sửa lõi; thêm `la_light/service` | Giữ kết quả nghiên cứu và CLI; dễ so sánh |
| D2 | Mock-first (`MockSession`, `MockDetector`, camera giả lập) với cấu trúc nút giao lấy từ mạng SUMO thật | Phát triển/demo không cần SUMO, LLM, GPU; frontend làm song song |
| D3 | OpenAPI **sinh từ code**, không viết tay; CI kiểm tra; TypeScript sinh từ OpenAPI | Không bao giờ lệch giữa backend và frontend |
| D4 | WebSocket chỉ để đẩy dữ liệu; lệnh điều khiển qua REST | Đơn giản, có mã lỗi HTTP, dễ ghi nhật ký |
| D5 | Một lần chạy tại một thời điểm | TraCI không an toàn khi dùng nhiều luồng; đủ cho phạm vi đồ án |
| D6 | Detector là plugin (`detect(frame) -> list[Detection]`) | Nhóm tự gắn model đã train mà không sửa phần khác |
| D7 | ROI lưu tọa độ chuẩn hóa 0..1 | Không phụ thuộc độ phân giải camera |
| D8 | Max-Pressure của chế độ camera dùng cùng tập hướng với lõi (`phase2movements`) | Nhất quán với MP gốc; ở 3way hướng rẽ phải "nhường đường" không được tính |
| D9 | Ở `SIM_MODE=real`, nạp `libsumo` trước khi mở SQLite | Trên Windows, `sqlite3.dll` của Python cũ hơn bản SUMO cần; nạp sai thứ tự thì libsumo lỗi DLL |

## 5. Bảo mật
- Mật khẩu: bcrypt. Token: JWT HS256, hết hạn sau `JWT_EXPIRE_MINUTES`.
- API key LLM: mã hóa Fernet; API không bao giờ trả lại key.
- Thẻ `<img>` cần `?token=` vì không gửi được header. Chấp nhận được cho mạng nội bộ; khi triển khai công khai nên dùng cookie HttpOnly.
- File sự kiện: tên chỉ gồm `[A-Za-z0-9_-]`, đường dẫn bị giới hạn trong `scenarios/<kịch bản>/events`, nên không thể ghi hay đọc ra ngoài thư mục này.

## 6. Triển khai
- **Phát triển:** `uvicorn backend.app.main:app --reload` + `npm run dev` (Vite proxy `/api`, `/ws`).
- **Demo / sản phẩm:** `docker compose up --build`: một container phục vụ cả API và frontend đã build. Dữ liệu nằm ở volume `/data`.
- **SUMO thật:** `pip install -r requirements-sim.txt`, đặt `SUMO_HOME`, `SIM_MODE=real` (Docker: `INSTALL_SUMO=true`).
