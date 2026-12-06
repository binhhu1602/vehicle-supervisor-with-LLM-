# Đặc tả yêu cầu phần mềm (SRS)

**Sản phẩm:** SmartLight Control Center — Phần mềm điều khiển giao thông tích hợp camera và LLM
**Phiên bản tài liệu:** 1.0 · 06/12/2026
**Tài liệu liên quan:** [architecture.md](architecture.md) · [test_plan.md](test_plan.md) · [user_manual.md](user_manual.md) · [README_DOAN.md](../README_DOAN.md)

---

## 1. Giới thiệu

### 1.1 Mục đích
Tài liệu mô tả đầy đủ yêu cầu chức năng và phi chức năng của SmartLight Control Center. Đây là ứng dụng web giúp trung tâm điều hành giao thông giám sát và điều khiển đèn tín hiệu tại một nút giao. Hệ thống dùng mô hình ngôn ngữ lớn (LLM) để ra quyết định có giải thích, và dùng camera để quan sát mật độ xe.

### 1.2 Phạm vi
- Điều khiển **một nút giao** mỗi lần chạy, trên mô phỏng SUMO (kịch bản `3way`, `4way` của LA-Light).
- Bốn bộ điều khiển: **LLM (LA-Light)**, **Max-Pressure**, **đèn cố định**, **thủ công**.
- Ba nguồn quan sát: **cảm biến vòng từ** (detector E2 của SUMO), **camera**, **kết hợp**.
- Camera lấy hình từ file video, luồng RTSP, ảnh chụp SUMO-GUI hoặc camera giả lập. **Bộ nhận diện xe có thể thay thế**: nhóm gắn model đã huấn luyện vào `vision/custom_detector.py`.
- Ngoài phạm vi: điều phối nhiều nút giao, kết nối tủ điều khiển đèn thật, huấn luyện model.

### 1.3 Thuật ngữ

| Thuật ngữ | Nghĩa |
|---|---|
| Pha (phase) | Một tổ hợp đèn xanh cho các hướng di chuyển không xung đột |
| Hướng di chuyển (movement) | Một cặp làn vào → làn ra, ký hiệu `<edge>--<l\|s\|r>` (rẽ trái / đi thẳng / rẽ phải), ví dụ `E0--s` |
| Độ chiếm dụng (occupancy) | % thời gian/diện tích làn có xe; `null` = không có dữ liệu |
| Max-Pressure (MP) | Thuật toán chọn pha có tổng độ chiếm dụng lớn nhất; được dùng làm "lời khuyên chuyên gia" cho LLM và làm phương án dự phòng |
| ROI | Vùng đa giác trên ảnh camera, gắn với một hướng di chuyển |
| Lần chạy (run) | Một phiên mô phỏng từ đầu đến khi kết thúc hoặc bị dừng |
| Chế độ mock | Chạy không cần SUMO và LLM, dữ liệu giả lập theo đúng cấu trúc thật |

---

## 2. Mô tả tổng quan

### 2.1 Bối cảnh
Đèn cố định và các thuật toán cổ điển xử lý kém các tình huống như xe cứu thương, tai nạn chặn làn hay cảm biến hỏng. Lõi LA-Light (đã có trong repo) cho phép LLM đóng vai cảnh sát giao thông: gọi công cụ để quan sát rồi chọn pha kèm lời giải thích. SmartLight bổ sung những gì một phần mềm vận hành cần: giao diện, quản lý người dùng, camera, lưu trữ, giám sát trực tiếp, can thiệp và báo cáo.

### 2.2 Tác nhân

| Tác nhân | Mô tả | Quyền |
|---|---|---|
| Admin | Quản trị hệ thống | Toàn quyền |
| Operator | Người vận hành | Tạo/điều khiển lần chạy, can thiệp, tạo sự kiện, bật/tắt xem trước camera, xem cấu hình LLM |
| Viewer | Người xem | Chỉ xem giám sát, lịch sử, so sánh |
| Dịch vụ LLM | API tương thích OpenAI | — |
| SUMO | Trình mô phỏng giao thông | — |
| Camera | Nguồn hình ảnh | — |

### 2.3 Ràng buộc
- Python ≥ 3.10, Node.js ≥ 20; SQLite; chạy được trên Windows và Linux.
- Mỗi thời điểm chỉ có **một** lần chạy hoạt động, vì thư viện TraCI/libsumo không an toàn khi gọi từ nhiều luồng.
- Mỗi quyết định của LLM mất 1–10 giây, nên mô phỏng không chạy theo thời gian thực khi dùng LLM.

### 2.4 Giả định
- Vị trí camera cố định; ROI được vẽ một lần cho mỗi camera.
- Thông tin xe ưu tiên lấy từ mô phỏng (giả định có thiết bị V2X), vì model nhận diện phổ thông không phân biệt xe cứu thương.

---

## 3. Use case

Sơ đồ: [diagrams/use_case.puml](diagrams/use_case.puml)

| ID | Use case | Tác nhân chính |
|---|---|---|
| UC01 | Đăng nhập / đăng xuất | Tất cả |
| UC02 | Quản lý người dùng & phân quyền | Admin |
| UC03 | Quản lý cấu hình LLM (+ kiểm tra kết nối) | Admin |
| UC04 | Quản lý camera & vẽ ROI (+ xem trước) | Admin (xem trước: Operator) |
| UC05 | Quản lý kịch bản sự kiện | Operator |
| UC06 | Tạo & bắt đầu lần chạy | Operator |
| UC07 | Tạm dừng / tiếp tục / dừng lần chạy | Operator |
| UC08 | Giám sát trực tiếp | Viewer |
| UC09 | Can thiệp thủ công (ép pha) | Operator |
| UC10 | Xem lịch sử & phát lại từng bước | Viewer |
| UC11 | So sánh lần chạy & xuất báo cáo | Viewer |

### 3.1 UC06 — Tạo & bắt đầu lần chạy
- **Tiền điều kiện:** đã đăng nhập với vai trò Operator hoặc Admin; không có lần chạy nào đang hoạt động.
- **Luồng chính:**
  1. Operator mở trang *Lần chạy* → *Tạo lần chạy*.
  2. Chọn kịch bản (3way/4way), file sự kiện, bộ điều khiển, cấu hình LLM (nếu là LLM), nguồn quan sát, camera, giới hạn thời gian.
  3. Bấm *Bắt đầu chạy*.
  4. Hệ thống kiểm tra dữ liệu, bật camera nếu cần, tạo bản ghi lần chạy (`queued`) và khởi động mô phỏng trong luồng riêng.
  5. Hệ thống chuyển sang trang *Giám sát trực tiếp* (UC08).
- **Luồng thay thế / ngoại lệ:**
  - 4a. Đang có lần chạy khác → lỗi `RUN_ALREADY_ACTIVE` (409).
  - 4b. File sự kiện không tồn tại hoặc nằm ngoài `scenarios/<kịch bản>/events` → `EVENT_CONFIG_NOT_FOUND`.
  - 4c. Nguồn quan sát `camera`/`fused` mà không chọn camera → `CAMERA_REQUIRED`. Camera thuộc kịch bản khác → `CAMERA_SCENARIO_MISMATCH`.
  - 4d. Bộ nhận diện `custom` chưa được cài → `DETECTOR_NOT_IMPLEMENTED`.
  - 4e. Ở chế độ `real`, bộ điều khiển LLM mà không có cấu hình LLM → `LLM_PROFILE_REQUIRED`.
  - 4f. SUMO lỗi khi đang chạy → lần chạy chuyển `failed`, kèm thông báo lỗi.
- **Hậu điều kiện:** lần chạy ở trạng thái `running`; mỗi bước được lưu vào `run_steps`.

### 3.2 UC08 — Giám sát trực tiếp
- **Luồng chính:**
  1. Người dùng mở *Giám sát trực tiếp*. Mặc định hiển thị lần chạy đang hoạt động, nếu không có thì lần chạy gần nhất.
  2. Trình duyệt kết nối WebSocket `/ws/runs/{id}`. Hệ thống gửi ngay trạng thái, cấu trúc nút giao và bước gần nhất.
  3. Sau mỗi bước, giao diện cập nhật:
     - Sơ đồ nút giao: màu làn theo độ chiếm dụng, đèn xanh/đỏ, 🚑, ⚠️.
     - Thanh độ chiếm dụng (kèm số xe từ camera).
     - Hình camera có khung nhận diện.
     - Quyết định kèm giải thích, các tool LLM đã gọi, có trùng Max-Pressure hay không.
     - Cảnh báo và biểu đồ áp lực theo pha.
  4. Khi lần chạy kết thúc, hiển thị bảng kết quả.
- **Ngoại lệ:** mất kết nối thì tự kết nối lại với độ trễ tăng dần (tối đa 10 giây). Token sai thì đóng kết nối với mã 4401.

### 3.3 UC09 — Can thiệp thủ công
- **Tiền điều kiện:** lần chạy ở trạng thái `running` hoặc `paused`.
- **Luồng chính:**
  1. Operator chọn pha và số bước giữ (1–100), bấm *Ép pha*.
  2. Hệ thống ghi `override_logs` và phát cảnh báo `OVERRIDE`.
  3. Trong N bước tiếp theo, pha được ép bỏ qua bộ điều khiển (nguồn quyết định `manual_override`).
  4. Bấm *Hủy can thiệp* thì bộ điều khiển tiếp tục quyết định từ bước sau.
- **Ngoại lệ:** pha không tồn tại → `INVALID_PHASE`; lần chạy không hoạt động → `RUN_NOT_ACTIVE`.

---

## 4. Yêu cầu chức năng

| ID | Yêu cầu | UC | Kiểm thử |
|---|---|---|---|
| FR01 | Xác thực JWT; 3 vai trò `admin`/`operator`/`viewer`; tài khoản bị khóa không đăng nhập được | UC01–02 | `test_auth_users.py` |
| FR02 | Lưu cấu hình LLM; API key mã hóa (Fernet), chỉ trả về 4 ký tự cuối; có nút kiểm tra kết nối | UC03 | `test_llm_profile_*`, `test_api_key_encrypted_at_rest` |
| FR03 | Camera với nguồn `video_file`/`rtsp`/`sumo_screenshot`/`mock`; ROI là đa giác chuẩn hóa 0..1 gắn `movement_id`; xem trước, ảnh chụp, luồng MJPEG | UC04 | `test_camera_*`, `vision/tests` |
| FR04 | Tạo file sự kiện qua form; kiểm tra tên đường, cảm biến, mã trùng; dùng đúng bộ phân tích của lõi | UC05 | `test_scenarios_and_event_configs` |
| FR05 | Chọn bộ điều khiển `llm`/`maxpressure`/`fixtime`/`manual` | UC06 | `test_session.py` |
| FR06 | Chọn nguồn quan sát `detector`/`camera`/`fused`; LLM có thêm tool `get_camera_observation` | UC06 | `test_camera_mode_mp_and_llm_snapshot`, `test_run_with_camera_observation` |
| FR07 | Đẩy trạng thái mỗi bước qua WebSocket ngay sau khi bước xong; message đúng JSON Schema | UC08 | `test_ws.py` |
| FR08 | Hiển thị giải thích, tool đã gọi, độ trễ, so sánh với Max-Pressure | UC08 | `frontend.test.tsx`, e2e |
| FR09 | Ép pha có ghi nhật ký người thực hiện và thời điểm | UC09 | `test_pause_resume_override_stop`, `test_override_applies_to_decisions` |
| FR10 | LLM lỗi hoặc trả kết quả sai → Max-Pressure + cảnh báo `LLM_FALLBACK` | UC08 | `test_llm_api_error_falls_back_to_mp` |
| FR11 | Lưu mọi bước (trạng thái + quyết định); phát lại theo thanh trượt | UC10 | `test_create_run_and_finish` |
| FR12 | So sánh thời gian di chuyển/chờ, tách xe thường và xe ưu tiên; xuất CSV/JSON | UC11 | `test_compare_and_export` |
| FR13 | Cảnh báo khi trạng thái chuyển: xe ưu tiên, tai nạn, hỏng cảm biến, mất camera | UC08 | `test_alerts_fire_once_per_transition`, `test_camera_offline_alert` |

## 5. Yêu cầu phi chức năng

| ID | Yêu cầu | Cách đáp ứng |
|---|---|---|
| NFR01 | Chạy đầy đủ ở chế độ mock, không cần SUMO/LLM/GPU | `SIM_MODE=mock`, `MockSession`, `MockDetector`, camera giả lập |
| NFR02 | Cài đặt dễ: một lệnh Docker, hoặc vài lệnh pip/npm | `Dockerfile`, `docker-compose.yml`, README_DOAN mục 9 |
| NFR03 | Bí mật không nằm trong mã nguồn | `.env` (bị .gitignore), API key mã hóa trong DB |
| NFR04 | Độ phủ test backend ≥ 70% | CI chạy `pytest --cov` |
| NFR05 | Giao diện tiếng Việt, dùng được trên màn hình ≥ 1280px và trên điện thoại | Tailwind responsive; ảnh kiểm tra ở 1500px và 390px |
| NFR06 | Không phá vỡ lõi nghiên cứu: CLI `run_*.py` vẫn chạy như cũ | Không sửa `la_light/env`, `la_light/llm`, `run_*.py`; test `test_cli_still_runs` |
| NFR07 | Lỗi một thành phần (camera, LLM) không làm dừng mô phỏng | Camera lỗi → `offline`; LLM lỗi → Max-Pressure |
| NFR08 | Contract API là nguồn sự thật, không lệch với code | `contracts/openapi.json` sinh từ code; CI kiểm tra; kiểu TS sinh từ contract |
