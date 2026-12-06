# Hướng dẫn sử dụng SmartLight Control Center

## 1. Khởi động

### Cách 1: Docker (khuyên dùng cho demo)
```bash
cp .env.example .env              # sửa JWT_SECRET, ADMIN_PASSWORD
docker compose up --build         # mở http://localhost:8000
```

### Cách 2: Chạy trực tiếp
```bash
python -m venv .venv && .venv\Scripts\activate          # Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements.txt
cd frontend && npm install && npm run build && cd ..
uvicorn backend.app.main:app --port 8000                # mở http://localhost:8000
```
Khi phát triển giao diện, chạy thêm `cd frontend && npm run dev` rồi mở http://localhost:5173.

### Chạy với SUMO thật
```bash
pip install -r requirements-sim.txt
# đặt SUMO_HOME = kết quả của: python -c "import sumo; print(sumo.SUMO_HOME)"
# trong .env: SIM_MODE=real
```

Đăng nhập lần đầu bằng `admin` / `admin123` (hoặc giá trị trong `.env`), rồi **đổi mật khẩu** ở trang *Người dùng*.

## 2. Các trang

| Trang | Ai dùng | Làm gì |
|---|---|---|
| Giám sát trực tiếp | Mọi người | Xem nút giao, camera, độ chiếm dụng, quyết định và giải thích, cảnh báo, biểu đồ áp lực theo pha. Operator có thêm nút tạm dừng/dừng/ép pha |
| Lần chạy | Mọi người | Danh sách lần chạy; Operator tạo lần chạy mới |
| Chi tiết lần chạy | Mọi người | Chỉ số giao thông, biểu đồ, phát lại từng bước, nhật ký quyết định và can thiệp, tải CSV/JSON |
| So sánh | Mọi người | Chọn nhiều lần chạy → biểu đồ và bảng chỉ số |
| Camera | Mọi người (Admin: thêm/sửa) | Thêm camera, xem trước, xem số xe theo hướng, vẽ ROI |
| Kịch bản | Mọi người (Operator: tạo) | Xem pha và file sự kiện; tạo file sự kiện mới bằng form |
| Cấu hình LLM | Operator (xem), Admin | Thêm model/endpoint/API key; bấm *Kiểm tra* để thử kết nối |
| Người dùng | Admin | Thêm, đổi vai trò, đặt lại mật khẩu, khóa/mở khóa |

## 3. Các thao tác thường gặp

### 3.1 Chạy thử nhanh (không cần gì thêm)
1. *Camera* → *+ Thêm camera* → nguồn **Camera giả lập**, nút giao **4way** → *Thêm camera*. ROI mặc định được tạo sẵn.
2. *Lần chạy* → *+ Tạo lần chạy*:
   - kịch bản 4way, sự kiện `special_vehicles_accident`;
   - bộ điều khiển **LLM**, nguồn quan sát **Cảm biến + camera**, chọn camera vừa tạo;
   - bấm *Bắt đầu chạy*.
3. Trang giám sát mở ra. Theo dõi:
   - **🚑** xuất hiện khoảng giây 20–70: LLM ưu tiên pha phục vụ xe cứu thương;
   - **⚠️** tai nạn khoảng giây 150–200;
   - **cảm biến hỏng** khoảng giây 300–350: thanh hiện "hỏng".
4. Tạo thêm hai lần chạy với **Max-Pressure** và **Đèn cố định** cùng sự kiện, rồi vào *So sánh*.

### 3.2 Can thiệp thủ công
Ở *Giám sát trực tiếp* → khung *Can thiệp thủ công*: chọn pha và số bước giữ (mỗi bước khoảng 5 giây mô phỏng) → *Ép pha*. Muốn trả quyền cho bộ điều khiển thì bấm *Hủy can thiệp*. Mọi thao tác được ghi nhật ký kèm tên người làm.

### 3.3 Dùng LLM thật
1. *Cấu hình LLM* → *+ Thêm* → chọn mẫu (OpenAI / DeepSeek / Ollama) → nhập API key → *Thêm cấu hình*.
2. Bấm *Kiểm tra* và chờ thấy "✓ Model replied: 'OK'".
3. Đặt `SIM_MODE=real` (cần SUMO), tạo lần chạy với bộ điều khiển LLM và chọn cấu hình vừa tạo.

### 3.4 Gắn camera thật hoặc video
1. *Camera* → nguồn **File video** (đường dẫn trên máy chủ, ví dụ `data/videos/nga_tu.mp4`) hoặc **Camera IP (RTSP)**. Bộ nhận diện chọn **custom (model đã train)**. Điểm neo chọn **đáy-giữa** với camera nhìn xiên.
2. Bấm *Xem trước* → tab *Vẽ vùng ROI* → chọn hướng → bấm các đỉnh quanh làn → *Xong vùng*. Lặp lại cho từng làn hoặc hướng → *Lưu ROI*.
3. Tab *Hình ảnh & đếm xe*: kiểm tra số xe theo từng hướng có hợp lý không.

### 3.5 Tạo sự kiện mới
*Kịch bản* → *+ Sự kiện mới* → thêm xe ưu tiên (đường vào/ra, thời điểm), tai nạn (đường, làn, vị trí, thời lượng), hỏng cảm biến → *Lưu*. File mới xuất hiện trong form tạo lần chạy.

## 4. Gắn model nhận diện xe của nhóm

Chỉ cần sửa **một file**: [vision/custom_detector.py](../vision/custom_detector.py).

```python
# vision/custom_detector.py  (ví dụ với model Ultralytics; thay bằng model của nhóm)
from ultralytics import YOLO
from vision.types import Detection

class CustomDetector:
    def __init__(self, model_path=None, confidence=0.35, **options):
        self.model = YOLO(model_path or "models/vehicle_detector.pt")
        self.confidence = confidence

    def detect(self, frame):
        result = self.model(frame, conf=self.confidence, verbose=False)[0]
        names = result.names
        return [Detection(*box.xyxy[0].tolist(), label=names[int(box.cls)], confidence=float(box.conf))
                for box in result.boxes]
```

- Đặt file trọng số vào `models/` (thư mục này bị `.gitignore` bỏ qua), và ghi `VISION_MODEL_PATH=models/...` trong `.env`.
- Kiểm tra nhanh: `python -m vision.check_detector anh_nga_tu.jpg --out ket_qua.jpg`.
- Nếu model nằm ở package khác: `VISION_DETECTOR_CLASS=goi_cua_nhom.module:TenLop`.
- `label` là chuỗi tự do. Các nhãn được đếm riêng trong `classes`, ví dụ `{"car": 3, "motorcycle": 5}`, và hiển thị trên giao diện.
- Nếu model của nhóm đã tự đếm theo làn, vẫn chỉ cần trả về các hộp; phần đếm theo ROI do `LaneCounter` đảm nhận.

## 5. Xử lý sự cố

| Hiện tượng | Cách xử lý |
|---|---|
| "Another run is active" | Dừng lần chạy đang chạy ở *Giám sát trực tiếp* |
| `DETECTOR_NOT_IMPLEMENTED` | Chưa cài `vision/custom_detector.py`; dùng detector `mock` hoặc gắn model (mục 4) |
| Camera "offline" | Kiểm tra đường dẫn video / URL RTSP; xem lỗi ở tab *Hình ảnh & đếm xe* |
| Lần chạy `failed`: "DLL load failed ... _libsumo" | Chạy backend với `SIM_MODE=real` để backend nạp libsumo trước SQLite; không import sqlite3 trước khi tạo app |
| LLM lỗi liên tục (cảnh báo "LLM lỗi, chuyển Max-Pressure") | Bấm *Kiểm tra* ở *Cấu hình LLM*; kiểm tra key, base URL, model |
