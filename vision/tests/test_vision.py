import json
import time
from pathlib import Path

import cv2
import jsonschema
import numpy as np
import pytest

from vision.counter import LaneCounter
from vision.detector import MockDetector, load_detector
from vision.pipeline import CameraPipeline
from vision.sources import MockFrameSource, PushFrameSource, VideoFileSource, mock_lanes, mock_rois
from vision.types import CameraConfig, Detection, RoiConfig

SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "contracts" / "ws_messages.schema.json").read_text())
OBS_SCHEMA = {**SCHEMA["$defs"]["CameraObservation"], "$defs": SCHEMA["$defs"]}


def square(movement, x1, y1, x2, y2):
    return RoiConfig(movement, [(x1, y1), (x2, y1), (x2, y2), (x1, y2)])


def test_counter_assigns_by_anchor_and_estimates_occupancy():
    counter = LaneCounter([square("E0--s", 0, 0, 0.5, 1), square("E0--l", 0.5, 0, 1, 1)], anchor="bottom_center")
    dets = [
        Detection(10, 10, 30, 50, "car"),
        Detection(20, 60, 40, 100, "bus"),  # left half
        Detection(60, 10, 80, 30, "car"),
    ]  # right half
    obs = counter.count(dets, 100, 100, camera_id="cam_1")
    jsonschema.validate(obs, OBS_SCHEMA)
    assert obs["movements"]["E0--s"]["vehicle_count"] == 2
    assert obs["movements"]["E0--s"]["classes"] == {"car": 1, "bus": 1}
    # covered area 20*40 + 20*40 = 1600 of 5000
    assert obs["movements"]["E0--s"]["occupancy_est"] == pytest.approx(32.0)
    assert obs["movements"]["E0--l"]["occupancy_est"] == pytest.approx(8.0)
    assert obs["total_detections"] == 3


def test_counter_overlapping_boxes_counted_once_in_area():
    counter = LaneCounter([square("m--s", 0, 0, 1, 1)], anchor="center")
    obs = counter.count([Detection(0, 0, 50, 50), Detection(0, 0, 50, 50)], 100, 100)
    assert obs["movements"]["m--s"]["vehicle_count"] == 2
    assert obs["movements"]["m--s"]["occupancy_est"] == pytest.approx(25.0)


def test_counter_merges_multiple_rois_of_one_movement():
    counter = LaneCounter([square("m--s", 0, 0, 0.5, 1), square("m--s", 0.5, 0, 1, 1)], anchor="center")
    obs = counter.count([Detection(0, 0, 50, 100), Detection(60, 0, 70, 10)], 100, 100)
    assert obs["movements"]["m--s"]["vehicle_count"] == 2
    assert obs["movements"]["m--s"]["occupancy_est"] == pytest.approx(51.0)


def test_roi_validation():
    with pytest.raises(ValueError):
        RoiConfig("x--s", [(0, 0), (1, 1)])
    with pytest.raises(ValueError):
        RoiConfig("x--s", [(0, 0), (2, 0), (1, 1)])


@pytest.mark.parametrize("scenario,count", [("4way", 12), ("3way", 6)])
def test_mock_scene_matches_scenario_movements(scenario, count):
    from la_light.service.mock_session import MOCK_LAYOUTS

    movements = {movement for _, movement, _ in mock_lanes(scenario)}
    assert len(movements) == count
    assert movements == set(MOCK_LAYOUTS[scenario]["lanes"])


def test_mock_detector_finds_mock_vehicles():
    source = MockFrameSource("4way", clock=lambda: 3.0)
    frame = source.read()
    dets = MockDetector().detect(frame)
    assert len(dets) > 10
    counter = LaneCounter(mock_rois("4way"), anchor="center")
    obs = counter.count(dets, frame.shape[1], frame.shape[0])
    assert sum(m["vehicle_count"] for m in obs["movements"].values()) == len(dets)


def test_pipeline_runs_and_goes_offline_when_stale():
    config = CameraConfig(
        "cam_1", "mock", "4way", rois=mock_rois("4way"), target_fps=20, anchor="center", stale_seconds=0.3
    )
    source = PushFrameSource()
    pipeline = CameraPipeline(config, source=source)
    assert pipeline.latest_observation()["status"] == "offline"
    pipeline.start()
    try:
        source.push(MockFrameSource("4way", clock=lambda: 1.0).read())
        deadline = time.monotonic() + 3
        while pipeline.latest_observation()["status"] == "offline" and time.monotonic() < deadline:
            time.sleep(0.02)
        obs = pipeline.latest_observation()
        jsonschema.validate(obs, OBS_SCHEMA)
        assert obs["status"] in ("ok", "degraded") and obs["total_detections"] > 0
        jpeg = pipeline.latest_jpeg()
        assert jpeg and jpeg[:2] == b"\xff\xd8"
        time.sleep(0.5)
        assert pipeline.latest_observation()["status"] == "offline"
    finally:
        pipeline.stop()


def test_video_file_source_loops(tmp_path):
    path = str(tmp_path / "clip.avi")
    writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"MJPG"), 5, (64, 48))
    for i in range(3):
        writer.write(np.full((48, 64, 3), i * 40, np.uint8))
    writer.release()
    source = VideoFileSource(path)
    frames = [source.read() for _ in range(5)]
    source.close()
    assert all(f is not None and f.shape == (48, 64, 3) for f in frames)


def test_load_detector_custom_template_and_class_path(tmp_path):
    with pytest.raises(FileNotFoundError):  # the trained model, with weights that do not exist
        load_detector("custom", options={"model_path": str(tmp_path / "missing.pt")})
    detector = load_detector("custom", class_path="vision.detector:MockDetector")
    assert isinstance(detector, MockDetector)
    with pytest.raises(ValueError):
        load_detector("yolo")
