"""CameraPipeline: background thread running source -> detector -> counter, keeping the latest result."""

from __future__ import annotations

import threading
import time
from collections import deque
from copy import deepcopy

import cv2
import numpy as np
from loguru import logger

from vision.counter import LaneCounter, utc_now
from vision.detector import VehicleDetector, load_detector
from vision.sources import FrameSource, PushFrameSource, open_source
from vision.types import CameraConfig, Detection


def annotate(frame: np.ndarray, counter: LaneCounter, detections: list[Detection], observation: dict) -> np.ndarray:
    """Draw ROIs (with count / occupancy) and detection boxes."""
    out = frame.copy()
    h, w = out.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX
    for det in detections:
        cv2.rectangle(out, (int(det.x1), int(det.y1)), (int(det.x2), int(det.y2)), (0, 0, 255), 1)
    for movement_id, polygon in counter.polygons(w, h):
        cv2.polylines(out, [np.array(polygon.exterior.coords, dtype=np.int32)], True, (255, 255, 0), 1)
        count = str(observation["movements"].get(movement_id, {}).get("vehicle_count", 0))
        cx, cy = polygon.representative_point().coords[0]
        (tw, th), _ = cv2.getTextSize(count, font, 0.4, 1)
        x, y = int(cx - tw / 2), int(cy + th / 2)
        cv2.rectangle(out, (x - 2, y - th - 2), (x + tw + 2, y + 2), (0, 0, 0), -1)
        cv2.putText(out, count, (x, y), font, 0.4, (255, 255, 255), 1, cv2.LINE_AA)
    rows = [
        f"{m}: {v['vehicle_count']} veh {v['occupancy_est']:.0f}%" for m, v in sorted(observation["movements"].items())
    ]
    rows.append(f"total {observation['total_detections']}  {observation.get('fps') or 0:.1f} fps")
    cv2.rectangle(out, (4, 4), (170, 10 + 14 * len(rows)), (0, 0, 0), -1)
    for i, row in enumerate(rows):
        cv2.putText(out, row, (8, 18 + 14 * i), font, 0.38, (255, 255, 255), 1, cv2.LINE_AA)
    return out


class CameraPipeline:
    def __init__(
        self, config: CameraConfig, detector: VehicleDetector | None = None, source: FrameSource | None = None
    ) -> None:
        self.config = config
        self.detector = detector or load_detector(config.detector, config.confidence, config.detector_options)
        self.source = source or open_source(config)
        self.counter = LaneCounter(config.rois, config.anchor)
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._observation: dict | None = None
        self._raw_jpeg: bytes | None = None
        self._annotated_jpeg: bytes | None = None
        self._last_frame_at: float | None = None
        self._frame_times: deque[float] = deque(maxlen=20)
        self.last_error: str | None = None

    # ---- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name=f"camera-{self.config.camera_id}", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        self.source.close()

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())

    def push_frame(self, frame: np.ndarray) -> None:
        """Feed a frame from another thread (only for PushFrameSource-based cameras)."""
        if not isinstance(self.source, PushFrameSource):
            raise TypeError("push_frame needs a push-based source (sumo_screenshot)")
        self.source.push(frame)

    def _loop(self) -> None:
        period = 1.0 / self.config.target_fps if self.config.target_fps > 0 else 0.0
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                frame = self.source.read()
                if frame is not None:
                    self.process(frame)
                    self.last_error = None
            except Exception as exc:  # keep the camera thread alive; report offline via staleness
                if self.last_error != str(exc):
                    logger.warning("Camera {} error: {}", self.config.camera_id, exc)
                self.last_error = str(exc)
            self._stop.wait(max(0.0, period - (time.monotonic() - started)) or 0.01)

    # ---- processing ------------------------------------------------------------
    def process(self, frame: np.ndarray) -> dict:
        h, w = frame.shape[:2]
        detections = [d for d in self.detector.detect(frame) if d.confidence >= self.config.confidence]
        now = time.monotonic()
        self._frame_times.append(now)
        fps = None
        if len(self._frame_times) >= 2:
            span = self._frame_times[-1] - self._frame_times[0]
            fps = (len(self._frame_times) - 1) / span if span > 0 else None
        status = "degraded" if fps is not None and fps < 0.5 * self.config.target_fps else "ok"
        observation = self.counter.count(detections, w, h, self.config.camera_id, fps, status)
        annotated = annotate(frame, self.counter, detections, observation)
        raw_ok, raw = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        ann_ok, ann = cv2.imencode(".jpg", annotated, [cv2.IMWRITE_JPEG_QUALITY, 80])
        with self._lock:
            self._observation = observation
            self._raw_jpeg = raw.tobytes() if raw_ok else None
            self._annotated_jpeg = ann.tobytes() if ann_ok else None
            self._last_frame_at = now
        return observation

    # ---- outputs -------------------------------------------------------------
    def latest_observation(self) -> dict:
        with self._lock:
            observation = deepcopy(self._observation)
            last = self._last_frame_at
        if observation is None or last is None or time.monotonic() - last > self.config.stale_seconds:
            return {
                "camera_id": self.config.camera_id,
                "captured_at": utc_now(),
                "status": "offline",
                "fps": None,
                "total_detections": 0,
                "movements": {},
                "error": self.last_error,
            }
        return observation

    def latest_jpeg(self, annotated: bool = True) -> bytes | None:
        with self._lock:
            return self._annotated_jpeg if annotated else self._raw_jpeg
