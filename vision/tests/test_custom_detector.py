"""CustomDetector (the team's trained YOLO model).

The first tests replace `ultralytics` with a fake, so they run in mock mode / CI without
PyTorch, a GPU or weights. Tests marked `model` use the real weights in models/ and are
skipped when those (or ultralytics) are missing.
"""

import importlib.util
import sys
import types
from pathlib import Path

import cv2
import jsonschema
import numpy as np
import pytest

from vision.counter import LaneCounter
from vision.custom_detector import DEFAULT_MODEL_PATH, CustomDetector, normalize_label, resolve_model_path
from vision.detector import load_detector
from vision.types import RoiConfig

from .test_vision import OBS_SCHEMA

SAMPLE = Path(__file__).parent / "data" / "vn_traffic_sample.jpg"
VEHICLES = {"car", "motorcycle", "bus", "truck", "emergency"}


class _Arr:
    """Mimics a torch tensor just enough: .cpu().numpy()."""

    def __init__(self, values):
        self.values = np.asarray(values)

    def cpu(self):
        return self

    def numpy(self):
        return self.values


class _Boxes:
    def __init__(self, xyxy, cls, conf, ids):
        self.xyxy, self.cls, self.conf = _Arr(xyxy), _Arr(cls), _Arr(conf)
        self.id = None if ids is None else _Arr(ids)

    def __len__(self):
        return len(self.cls.values)


class FakeYOLO:
    """names/ckpt like a real Ultralytics checkpoint; records how it was called."""

    calls: list = []

    def __init__(self, path):
        self.path = path
        self.names = {0: "car", 1: "motorbike", 2: "bus", 3: "truck"}
        self.ckpt = {"train_args": {"imgsz": 640}}

    def _result(self, with_ids):
        boxes = _Boxes(
            xyxy=[[10, 20, 50, 60], [100, 100, 120, 140], [0, 0, 90, 90], [5, 5, 15, 15]],
            cls=[0, 1, 2, 3],
            conf=[0.9, 0.8, 0.7, 0.6],
            ids=[7, 8, 9, 10] if with_ids else None,
        )
        return [types.SimpleNamespace(boxes=boxes)]

    def track(self, frame, **kwargs):
        FakeYOLO.calls.append(("track", kwargs))
        return self._result(with_ids=True)

    def predict(self, frame, **kwargs):
        FakeYOLO.calls.append(("predict", kwargs))
        return self._result(with_ids=False)


@pytest.fixture
def fake_ultralytics(monkeypatch, tmp_path):
    FakeYOLO.calls = []
    monkeypatch.setitem(sys.modules, "ultralytics", types.SimpleNamespace(YOLO=FakeYOLO))
    weights = tmp_path / "w.pt"
    weights.write_bytes(b"fake")
    return weights


FRAME = np.zeros((160, 160, 3), np.uint8)  # 25 600 px: the 90x90 box (31.6 %) passes, max_box_frac=0.3 drops it


def test_converts_tracked_boxes_to_detections(fake_ultralytics):
    detector = CustomDetector(str(fake_ultralytics), confidence=0.4, track=True)
    detections = detector.detect(FRAME)
    assert [d.label for d in detections] == ["car", "motorcycle", "bus", "truck"]  # motorbike normalized
    assert [d.track_id for d in detections] == [7, 8, 9, 10]
    assert (detections[0].x1, detections[0].y1, detections[0].x2, detections[0].y2) == (10, 20, 50, 60)
    assert detections[0].confidence == pytest.approx(0.9)
    method, kwargs = FakeYOLO.calls[-1]
    assert method == "track" and kwargs["persist"] and kwargs["tracker"] == "bytetrack.yaml"
    assert kwargs["conf"] == 0.4 and kwargs["imgsz"] == 640  # imgsz read from the checkpoint
    assert "half" not in kwargs


def test_counting_mode_is_the_default(fake_ultralytics):
    detections = CustomDetector(str(fake_ultralytics), half=True).detect(FRAME)
    assert len(detections) == 4 and all(d.track_id is None for d in detections)
    method, kwargs = FakeYOLO.calls[-1]
    assert method == "predict" and kwargs["half"] is True


def test_options_filter_and_plain_detection(fake_ultralytics):
    detector = CustomDetector(str(fake_ultralytics), max_box_frac=0.3, classes=["car", "motorbike"], imgsz=800)
    detections = detector.detect(FRAME)
    assert [d.label for d in detections] == ["car", "motorcycle"]
    assert all(d.track_id is None for d in detections)
    method, kwargs = FakeYOLO.calls[-1]
    assert method == "predict" and kwargs["imgsz"] == 800
    oversized = CustomDetector(str(fake_ultralytics), max_box_frac=0.3).detect(FRAME)
    assert "bus" not in [d.label for d in oversized]  # 90x90 box covers > 30 % of the frame


def test_load_detector_passes_camera_options(fake_ultralytics, monkeypatch):
    monkeypatch.delenv("VISION_DETECTOR_CLASS", raising=False)
    monkeypatch.setenv("VISION_MODEL_PATH", str(fake_ultralytics))
    detector = load_detector("custom", confidence=0.55, options={"iou": 0.6})
    assert isinstance(detector, CustomDetector)
    assert detector.model_path == str(fake_ultralytics) and detector.confidence == 0.55 and detector.iou == 0.6


def test_clear_errors_for_missing_weights_or_library(tmp_path, monkeypatch):
    with pytest.raises(FileNotFoundError, match="VISION_MODEL_PATH"):
        CustomDetector(str(tmp_path / "missing.pt"))
    weights = tmp_path / "w.pt"
    weights.write_bytes(b"fake")
    monkeypatch.setitem(sys.modules, "ultralytics", None)  # import fails as if not installed
    with pytest.raises(ImportError, match="requirements-model.txt"):
        CustomDetector(str(weights))


def test_paths_and_labels():
    assert resolve_model_path("vision/custom_detector.py").name == "custom_detector.py"  # relative to repo root
    assert normalize_label("Motor_Bike") == "motor bike" and normalize_label("motorbike") == "motorcycle"
    assert normalize_label("Xe-May") == "motorcycle" and normalize_label("truck") == "truck"


# ---- real model ------------------------------------------------------------------------------
HAVE_MODEL = DEFAULT_MODEL_PATH.exists() and importlib.util.find_spec("ultralytics") is not None


@pytest.fixture(scope="module")
def real_detector():
    return CustomDetector()


@pytest.mark.model
@pytest.mark.skipif(not HAVE_MODEL, reason="no weights in models/ or ultralytics not installed")
def test_real_model_counts_vehicles_on_sample(real_detector):
    frame = cv2.imread(str(SAMPLE))
    assert frame is not None
    detections = real_detector.detect(frame)
    labels = [d.label for d in detections]
    # the sample is a busy Vietnamese roundabout: dozens of motorbikes and a few cars
    assert len(detections) >= 15, labels
    assert set(labels) <= VEHICLES
    assert labels.count("motorcycle") > len(labels) / 2
    h, w = frame.shape[:2]
    assert all(0 <= d.x1 < d.x2 <= w and 0 <= d.y1 < d.y2 <= h for d in detections)


@pytest.mark.model
@pytest.mark.skipif(not HAVE_MODEL, reason="no weights in models/ or ultralytics not installed")
def test_real_model_feeds_lane_counter(real_detector):
    frame = cv2.imread(str(SAMPLE))
    # left half / right half of the road as two movements
    counter = LaneCounter(
        [
            RoiConfig("E0--s", [(0, 0.3), (0.5, 0.3), (0.5, 1), (0, 1)]),
            RoiConfig("E1--s", [(0.5, 0.3), (1, 0.3), (1, 1), (0.5, 1)]),
        ]
    )
    h, w = frame.shape[:2]
    observation = counter.count(real_detector.detect(frame), w, h, camera_id="cam_test")
    jsonschema.validate(observation, OBS_SCHEMA)
    left, right = observation["movements"]["E0--s"], observation["movements"]["E1--s"]
    assert left["vehicle_count"] > right["vehicle_count"] > 0  # the crowd is on the left of the image
    assert 0 < left["occupancy_est"] <= 100
