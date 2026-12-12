"""Counting lines (vision/line_counter.py), stabiliser (vision/stabilizer.py) and their use in CameraPipeline."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import cv2
import jsonschema
import numpy as np
import pytest

from vision.line_counter import LineCounter, crosses, validate_lines
from vision.pipeline import CameraPipeline
from vision.stabilizer import Stabilizer, warp_points
from vision.types import CameraConfig, Detection, RoiConfig

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads((ROOT / "contracts" / "ws_messages.schema.json").read_text(encoding="utf-8"))
OBS_SCHEMA = {**SCHEMA["$defs"]["CameraObservation"], "$defs": SCHEMA["$defs"]}

W, H = 200, 100
LANE = RoiConfig("E0--s", [(0.2, 0.0), (0.8, 0.0), (0.8, 1.0), (0.2, 1.0)])  # travel lanes: x 40..160 px
LINE = {"E0--s": [(0.1, 0.5), (0.9, 0.5)]}  # y = 50 px, wider than the lanes (like a line over the pavement)


def car(x: float, y_bottom: float, tid: int | None, label: str = "car", conf: float = 0.9) -> Detection:
    return Detection(x - 5, y_bottom - 10, x + 5, y_bottom, label, conf, tid)


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


# ---- geometry -------------------------------------------------------------------------------
def test_crosses_segment_only():
    a, b = (0, 50), (100, 50)
    assert crosses((10, 40), (10, 60), a, b)
    assert crosses((10, 60), (10, 40), a, b)  # either direction
    assert not crosses((10, 40), (10, 49), a, b)
    assert not crosses((150, 40), (150, 60), a, b)  # beyond the segment's end
    # stopping exactly on the line and moving on counts once
    assert crosses((10, 40), (10, 50), a, b) != crosses((10, 50), (10, 60), a, b)


def test_validate_lines():
    assert validate_lines({"E0--s": [[0, 0.5], [1, 0.5]]}) == {"E0--s": [(0.0, 0.5), (1.0, 0.5)]}
    for bad in ([[0, 0.5]], [[0, 0.5], [1.5, 0.5]], [[0.3, 0.3], [0.3, 0.3]]):
        with pytest.raises(ValueError):
            validate_lines({"E0--s": bad})


# ---- LineCounter ----------------------------------------------------------------------------
def test_counts_each_track_once_inside_the_lane():
    counter = LineCounter(LINE, [LANE])
    for y in (30, 45, 55, 70, 40, 60):  # crosses, then wobbles back and forth over the line
        counter.update([car(100, y, tid=1)], W, H)
    assert counter.summary()["E0--s"]["line_count"] == 1


def test_ignores_vehicles_outside_the_lane_roi():
    """A bike on the pavement (x=25, outside the lane ROI) crossing the line is not traffic."""
    counter = LineCounter(LINE, [LANE])
    for y in (30, 70):
        counter.update([car(25, y, tid=7, label="motorcycle")], W, H)
    assert counter.summary()["E0--s"]["line_count"] == 0


def test_ignores_detections_without_track_id():
    counter = LineCounter(LINE, [LANE])
    for y in (30, 70):
        counter.update([car(100, y, tid=None)], W, H)
    assert counter.summary()["E0--s"]["line_count"] == 0


def test_class_is_voted_over_the_whole_track():
    """A truck seen as 'bus' in the crossing frame is still counted as a truck."""
    clock = Clock()
    counter = LineCounter(LINE, [LANE], clock=clock, forget_after_s=5)
    for y, label in ((20, "truck"), (30, "truck"), (45, "truck"), (55, "bus"), (65, "truck")):
        counter.update([car(100, y, tid=3, label=label)], W, H)
        clock.t += 0.1
    assert counter.summary()["E0--s"]["line_classes"] == {"truck": 1}
    clock.t += 10  # track ends: the class is frozen and its votes are dropped
    counter.update([], W, H)
    assert counter.summary()["E0--s"]["line_classes"] == {"truck": 1}
    assert counter._votes == {}


def test_flow_per_minute():
    clock = Clock()
    counter = LineCounter(LINE, [LANE], clock=clock, flow_window_s=60)
    for tid in range(6):  # one vehicle every 10 s
        clock.t += 10
        counter.update([car(100, 40, tid)], W, H)
        counter.update([car(100, 60, tid)], W, H)
    s = counter.summary()["E0--s"]
    assert s["line_count"] == 6 and s["flow_per_min"] == 6.0
    clock.t += 120
    assert counter.summary()["E0--s"]["flow_per_min"] == 0.0
    assert counter.summary()["E0--s"]["line_count"] == 6


# ---- Stabilizer -----------------------------------------------------------------------------
def textured(w: int = 640, h: int = 360, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img = cv2.GaussianBlur(rng.integers(0, 255, (h, w, 3), dtype=np.uint8), (0, 0), 2)
    for _ in range(60):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        cv2.rectangle(
            img,
            (x, y),
            (x + int(rng.integers(5, 40)), y + int(rng.integers(5, 40))),
            tuple(int(c) for c in rng.integers(0, 255, 3)),
            -1,
        )
    return img


def test_stabilizer_recovers_a_camera_shift():
    ref = textured()
    shift = np.float32([[1, 0, 14], [0, 1, -9]])  # camera moved: content now 14 px right, 9 px up
    frame = cv2.warpAffine(ref, shift, (ref.shape[1], ref.shape[0]), borderMode=cv2.BORDER_REFLECT)
    stab = Stabilizer(ref)
    H = stab.update(frame)
    assert stab.matched == 1
    ((x, y),) = warp_points([(300, 200)], H)  # a point of this frame, in reference coordinates
    assert abs(x - 286) < 1.5 and abs(y - 209) < 1.5


def test_stabilizer_keeps_last_homography_when_matching_fails():
    stab = Stabilizer(textured())
    stab.update(np.zeros((360, 640, 3), np.uint8))
    assert stab.failed == 1 and np.allclose(stab.H, np.eye(3))


# ---- CameraPipeline -------------------------------------------------------------------------
class ScriptedDetector:
    """Returns a prepared list of detections per call."""

    def __init__(self, frames: list[list[Detection]]) -> None:
        self.frames = list(frames)
        self.options: dict | None = None

    def detect(self, frame):
        return self.frames.pop(0) if self.frames else []


def test_pipeline_adds_line_counts_to_the_observation():
    frames = [[car(100, y, tid=1, label="bus"), car(25, y, tid=2)] for y in (30, 45, 60, 75)]
    config = CameraConfig(
        "cam_t",
        "mock",
        "4way",
        rois=[LANE],
        detector="mock",
        detector_options={"count_lines": {"E0--s": [[0.1, 0.5], [0.9, 0.5]]}},
    )
    pipe = CameraPipeline(config, detector=ScriptedDetector(frames), source=object())  # source unused by process()
    for _ in frames:
        observation = pipe.process(np.zeros((H, W, 3), np.uint8))
    m = observation["movements"]["E0--s"]
    assert m["line_count"] == 1 and m["line_classes"] == {"bus": 1}  # the pavement bike (x=25) is not counted
    assert m["vehicle_count"] == 1
    jsonschema.validate(observation, OBS_SCHEMA)
    assert pipe.latest_jpeg() is not None


def test_pipeline_turns_tracking_on_for_line_counting(monkeypatch):
    seen = {}

    def fake_load(kind, confidence, options):
        seen.update(options)
        return ScriptedDetector([])

    monkeypatch.setattr("vision.pipeline.load_detector", fake_load)
    config = CameraConfig(
        "cam_t",
        "mock",
        "4way",
        rois=[LANE],
        detector="custom",
        detector_options={"imgsz": 960, "count_lines": LINE, "stabilize": True},
    )
    pipe = CameraPipeline(config, source=object())
    assert seen == {"imgsz": 960, "track": True}  # pipeline keys are not passed to the detector
    assert pipe.line_counter is not None and pipe.stabilizer is not None


def test_pipeline_with_stabilizer_on_a_static_scene():
    ref = textured()
    config = CameraConfig("cam_t", "mock", "4way", rois=[LANE], detector="mock", stabilize=True)
    pipe = CameraPipeline(config, detector=ScriptedDetector([[car(300, 200, 1)]] * 3), source=object())
    for _ in range(3):
        observation = pipe.process(ref)
    assert pipe.stabilizer.matched == 3 and np.allclose(pipe.stabilizer.H, np.eye(3), atol=1e-2)
    jsonschema.validate(observation, OBS_SCHEMA)


def test_mock_camera_with_line_but_no_track_ids_still_works():
    """MockDetector has no tracker: the line simply counts nothing, nothing breaks (mock mode)."""
    config = CameraConfig("cam_m", "mock", "4way", detector="mock", count_lines={"E0--s": [(0.0, 0.5), (1.0, 0.5)]})
    pipe = CameraPipeline(config)
    frame = pipe.source.read()
    observation = pipe.process(frame)
    assert observation["movements"]["E0--s"]["line_count"] == 0
    jsonschema.validate(observation, OBS_SCHEMA)
    pipe.stop()


# ---- real model on the street video ---------------------------------------------------------
VIDEO = ROOT / "data" / "videos" / "street_9472.mov"
REFERENCE = ROOT / "data" / "videos" / "street_9472_ref.jpg"
HAVE_REAL = (
    VIDEO.exists()
    and REFERENCE.exists()
    and importlib.util.find_spec("ultralytics") is not None
    and (ROOT / "models" / "yolo12m_street_v5.pt").exists()
)


@pytest.mark.model
@pytest.mark.skipif(not HAVE_REAL, reason="street video, reference image, v5 weights or ultralytics missing")
def test_real_video_counts_the_truck_on_the_left_road():
    """IMG_9472, ~13-28 s at 15 fps: the orange SPX truck crosses the E0--s line (hand-checked)."""
    config = CameraConfig(
        "cam_9472",
        "video_file",
        str(VIDEO),
        detector="custom",
        rois=[RoiConfig("E0--s", [(0.3937, 0.4343), (0.512, 0.4343), (0.5552, 0.963), (0.037, 0.963)])],
        detector_options={
            "model_path": "models/yolo12m_street_v5.pt",
            "imgsz": 960,
            "count_lines": {"E0--s": [[0.537, 0.7407], [0.187, 0.7407]]},
            "stabilize": "data/videos/street_9472_ref.jpg",
        },
    )
    pipe = CameraPipeline(config, source=object())
    cap = cv2.VideoCapture(str(VIDEO))
    cap.set(cv2.CAP_PROP_POS_FRAMES, 390)
    observation = None
    for i in range(450):
        ok, frame = cap.read()
        assert ok
        if i % 2 == 0:
            observation = pipe.process(frame)
    cap.release()
    m = observation["movements"]["E0--s"]
    assert m["line_classes"].get("truck", 0) >= 1, m
    assert m["line_count"] >= 10 and pipe.stabilizer.failed == 0
