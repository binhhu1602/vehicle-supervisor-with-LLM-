"""The team's trained vehicle detector (T30).

Models
------
Both trained in the sibling `camera-perception` project:
- `models/yolo12m_street_v5.pt` (default when present): YOLO12m fine-tuned on Vietnamese street video
  shot from footbridges, plus Open Images photos for bus/truck/emergency. 5 classes
  `car, motorcycle, bus, truck, emergency`, trained at 960 px. On the held-out video IMG_9472
  (hand-checked labels) at 960 px: F1 0.813, mAP50 0.866, ~17 ms per 1080p frame (RTX 5060 Ti).
  Weakest class: truck (only 22 test boxes, F1 ~0.66).
- `models/traffic_best.pt` (fallback): YOLO11s, 4 classes `car, motorcycle, bus, truck`, 640 px;
  mAP50 0.764 on unseen traffic-camera scenes.

Setup
-----
1. `pip install -r vision/requirements-model.txt` (PyTorch with CUDA first, see that file).
2. Put the weights in `models/` (see above), or set VISION_MODEL_PATH in .env,
   or `detector_options.model_path` on a camera. `models/` is git-ignored: never commit weights.
3. Cameras page: detector "custom". Quick check: `python -m vision.check_detector image.jpg`.

detector_options (all optional, set per camera)
-----------------------------------------------
- model_path    weights file (.pt / .onnx / .engine); relative paths are tried from the repo root
- imgsz         inference size; default = size stored in the .pt (640). Exported models: pass it
- iou           NMS IoU threshold (0.5)
- device        "cpu", 0, "cuda:0"...; default: GPU if available
- half          FP16 on GPU (False)
- track         ByteTrack ids across frames (False). Turned on by the pipeline when the camera has
                count_lines (vision/line_counter.py needs ids); then use target_fps >= 10. For ROI
                counts alone keep it off: ByteTrack only reports a vehicle once it has been matched
                over several frames, so at a few fps it drops most of them (measured: 2-8 vs 12-37
                vehicles per frame on the demo video)
- max_box_frac  drop boxes larger than this fraction of the frame (0.35): on unseen scenes the
                model may call big structures (a bus-station roof) a "bus"; raise it for close-ups
- classes       keep only these labels, e.g. ["car", "motorcycle"] (default: all)
"""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from vision.types import Detection

REPO_ROOT = Path(__file__).resolve().parents[1]
MODEL_CANDIDATES = (REPO_ROOT / "models" / "yolo12m_street_v5.pt", REPO_ROOT / "models" / "traffic_best.pt")
DEFAULT_MODEL_PATH = next((p for p in MODEL_CANDIDATES if p.exists()), MODEL_CANDIDATES[-1])
DEFAULT_IMGSZ = 640

# Source-dataset names -> the labels the rest of SmartLight counts (CameraObservation.classes).
LABEL_ALIASES = {
    "motorbike": "motorcycle",
    "motor": "motorcycle",
    "moto": "motorcycle",
    "scooter": "motorcycle",
    "xe may": "motorcycle",
    "buses": "bus",
    "xe buyt": "bus",
    "lorry": "truck",
    "xe tai": "truck",
    "cars": "car",
    "xe hoi": "car",
    "ambulance": "emergency",
    "fire truck": "emergency",
    "police car": "emergency",
    "xe uu tien": "emergency",
}


def normalize_label(name: str) -> str:
    key = " ".join(str(name).strip().lower().replace("-", " ").replace("_", " ").split())
    return LABEL_ALIASES.get(key, key)


def resolve_model_path(model_path: str | Path | None) -> Path:
    """Absolute path, path relative to the working directory, or relative to the repo root."""
    if not model_path:
        path = DEFAULT_MODEL_PATH
    else:
        path = Path(model_path).expanduser()
        if not path.is_absolute() and not path.exists():
            path = REPO_ROOT / path
    if not path.exists():
        raise FileNotFoundError(
            f"Detector weights not found: {path}. Copy the trained model to models/yolo12m_street_v5.pt "
            "or set VISION_MODEL_PATH (see vision/custom_detector.py)."
        )
    return path


def model_imgsz(model, default: int = DEFAULT_IMGSZ) -> int:
    """Image size the weights were trained at (kept in a .pt checkpoint); exported models -> default."""
    imgsz = ((getattr(model, "ckpt", None) or {}).get("train_args") or {}).get("imgsz")
    if isinstance(imgsz, (list, tuple)):
        imgsz = max(imgsz)
    return int(imgsz) if imgsz else default


class CustomDetector:
    def __init__(
        self,
        model_path: str | None = None,
        confidence: float = 0.35,
        *,
        imgsz: int | None = None,
        iou: float = 0.5,
        device: str | int | None = None,
        half: bool = False,
        track: bool = False,
        max_box_frac: float = 0.35,
        classes: list[str] | None = None,
        **_: object,
    ) -> None:
        path = resolve_model_path(model_path)
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise ImportError(
                "The trained detector needs ultralytics + PyTorch: pip install -r vision/requirements-model.txt"
            ) from exc
        self.model_path = str(path)
        self.model = YOLO(self.model_path)
        self.confidence = float(confidence)
        self.imgsz = int(imgsz) if imgsz else model_imgsz(self.model)
        self.iou, self.device, self.half = float(iou), device, bool(half)
        self.track = bool(track)
        self.max_box_frac = float(max_box_frac)
        self.labels = {int(i): normalize_label(name) for i, name in self.model.names.items()}
        self.keep = {normalize_label(c) for c in classes} if classes else None
        self._lock = threading.Lock()  # one camera thread per detector, but check_detector/tests may share it

    def detect(self, frame: np.ndarray) -> list[Detection]:
        kwargs = {
            "conf": self.confidence,
            "iou": self.iou,
            "imgsz": self.imgsz,
            "device": self.device,
            "verbose": False,
        }
        if self.half:  # only when asked: newer ultralytics warns about the argument even when False
            kwargs["half"] = True
        with self._lock:
            if self.track:
                results = self.model.track(frame, persist=True, tracker="bytetrack.yaml", **kwargs)
            else:
                results = self.model.predict(frame, **kwargs)
        boxes = results[0].boxes if results else None
        if boxes is None or len(boxes) == 0:
            return []
        xyxy = boxes.xyxy.cpu().numpy()
        cls = boxes.cls.cpu().numpy().astype(int)
        conf = boxes.conf.cpu().numpy()
        ids = boxes.id.cpu().numpy().astype(int) if getattr(boxes, "id", None) is not None else [None] * len(cls)
        max_area = self.max_box_frac * float(frame.shape[0] * frame.shape[1])
        detections = []
        for (x1, y1, x2, y2), c, p, track_id in zip(xyxy, cls, conf, ids, strict=True):
            label = self.labels.get(int(c), str(c))
            if self.keep is not None and label not in self.keep:
                continue
            if (x2 - x1) * (y2 - y1) > max_area:
                continue
            detections.append(
                Detection(
                    float(x1),
                    float(y1),
                    float(x2),
                    float(y2),
                    label=label,
                    confidence=float(p),
                    track_id=None if track_id is None else int(track_id),
                )
            )
        return detections
