"""Frame sources: video file, RTSP stream, SUMO-GUI screenshots, and a synthetic mock camera."""

from __future__ import annotations

import math
import tempfile
import threading
import time
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from vision.types import CameraConfig, RoiConfig


class FrameSource(Protocol):
    def read(self) -> np.ndarray | None:
        """Return the next BGR frame, or None if no frame is available right now."""
        ...

    def close(self) -> None: ...


class VideoFileSource:
    """Plays a video file in a loop at (roughly) its native speed.

    The camera thread reads at its own target_fps (e.g. 5), usually far below the file's
    (e.g. 30). Each read() therefore returns the frame that is due by the clock and skips
    the ones in between, so traffic moves at real speed instead of 6x slower. Reads that
    come faster than the file's fps still advance one frame each.
    """

    SEEK_AFTER = 2.0  # seconds behind: seek instead of grabbing frame by frame

    def __init__(self, path: str, loop: bool = True, clock=time.monotonic) -> None:
        if not Path(path).exists():
            raise FileNotFoundError(f"Video not found: {path}")
        self.path, self.loop, self.clock = path, loop, clock
        self.cap = cv2.VideoCapture(path)
        if not self.cap.isOpened():
            raise RuntimeError(f"Cannot open video: {path}")
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        self.fps = fps if fps and 0 < fps <= 240 else 0.0  # 0: unknown -> plain sequential reads
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self._started: float | None = None
        self._played = 0  # frames consumed since _started

    def read(self) -> np.ndarray | None:
        now = self.clock()
        if self._started is None:
            self._started = now
        due = int((now - self._started) * self.fps + 1e-6)  # index of the frame that should show now
        behind = max(0, due - self._played) if self.fps else 0
        if behind > self.SEEK_AFTER * self.fps and self.frame_count > 0:
            position = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES))
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, (position + behind) % self.frame_count)
            self._played += behind
            behind = 0
        for _ in range(behind):
            if not self._advance():
                return None
        if not self._advance():
            return None
        ok, frame = self.cap.retrieve()
        return frame if ok else None

    def _advance(self) -> bool:
        ok = self.cap.grab()
        if not ok and self.loop:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok = self.cap.grab()
        if ok:
            self._played += 1
        return ok

    def close(self) -> None:
        self.cap.release()


class RtspSource:
    """Network camera; reconnects after failures (at most once every `retry_seconds`)."""

    def __init__(self, url: str, retry_seconds: float = 5.0) -> None:
        self.url, self.retry_seconds = url, retry_seconds
        self.cap: cv2.VideoCapture | None = None
        self._last_attempt = 0.0

    def read(self) -> np.ndarray | None:
        if self.cap is None or not self.cap.isOpened():
            if time.monotonic() - self._last_attempt < self.retry_seconds:
                return None
            self._last_attempt = time.monotonic()
            self.cap = cv2.VideoCapture(self.url)
        ok, frame = self.cap.read()
        if not ok:
            self.cap.release()
            self.cap = None
            return None
        return frame

    def close(self) -> None:
        if self.cap is not None:
            self.cap.release()


class PushFrameSource:
    """Holds the most recent frame pushed by another thread (e.g. the SUMO simulation thread)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._frame: np.ndarray | None = None

    def push(self, frame: np.ndarray) -> None:
        with self._lock:
            self._frame = frame

    def read(self) -> np.ndarray | None:
        with self._lock:
            frame, self._frame = self._frame, None
        return frame

    def close(self) -> None:
        pass


class SumoScreenshotSource(PushFrameSource):
    """Virtual camera from SUMO-GUI. Call `capture(conn)` from the SIMULATION thread after each step.

    TraCI writes a screenshot at the end of the next simulation step, so each call reads
    the file requested by the previous call and requests a new one. Needs use_gui=True.
    """

    def __init__(self, view_id: str = "View #0") -> None:
        super().__init__()
        self.view_id = view_id or "View #0"
        self._dir = Path(tempfile.mkdtemp(prefix="sumo_cam_"))
        self._index = 0

    def capture(self, conn) -> None:
        if conn is None or not hasattr(conn, "gui"):
            return
        previous = self._dir / f"shot_{self._index % 2}.png"
        if previous.exists():
            frame = cv2.imread(str(previous))
            if frame is not None:
                self.push(frame)
        self._index += 1
        conn.gui.screenshot(self.view_id, str(self._dir / f"shot_{self._index % 2}.png"))


# ---------------------------------------------------------------------------
# Mock camera: a synthetic top-down intersection with queues that rise and fall.
# ---------------------------------------------------------------------------
SIZE = 640
CENTER_LO, CENTER_HI = 260, 380
LANE_W = 20
# approach -> edge id per scenario; lane order from the median outward: l, s, r
APPROACH_EDGES = {
    "4way": {"west": "E0", "east": "-E1", "north": "E2", "south": "-E3"},
    "3way": {"west": "E0", "east": "-E1", "south": "E2"},
}
MOVEMENTS = {
    "4way": {e: "lsr" for e in ("E0", "-E1", "E2", "-E3")},
    "3way": {"E0": "ls", "-E1": "sr", "E2": "lr"},
}


def _lane_rect(approach: str, slot: int) -> tuple[int, int, int, int]:
    """Pixel rectangle (x1, y1, x2, y2) of lane `slot` (0 = next to the median) of an approach."""
    mid = SIZE // 2
    if approach == "west":  # drives east, right-hand traffic -> below the median
        return 0, mid + slot * LANE_W, CENTER_LO, mid + (slot + 1) * LANE_W
    if approach == "east":  # drives west -> above the median
        return CENTER_HI, mid - (slot + 1) * LANE_W, SIZE, mid - slot * LANE_W
    if approach == "north":  # drives south -> left of the median
        return mid - (slot + 1) * LANE_W, 0, mid - slot * LANE_W, CENTER_LO
    return mid + slot * LANE_W, CENTER_HI, mid + (slot + 1) * LANE_W, SIZE  # south, drives north


def mock_lanes(scenario: str) -> list[tuple[str, str, tuple[int, int, int, int]]]:
    """[(approach, movement_id, rect)] for the mock scene."""
    lanes = []
    for approach, edge in APPROACH_EDGES[scenario].items():
        for slot, turn in enumerate("lsr"):
            if turn in MOVEMENTS[scenario][edge]:
                lanes.append((approach, f"{edge}--{turn}", _lane_rect(approach, slot)))
    return lanes


def mock_rois(scenario: str) -> list[RoiConfig]:
    return [
        RoiConfig(
            movement, [(x1 / SIZE, y1 / SIZE), (x2 / SIZE, y1 / SIZE), (x2 / SIZE, y2 / SIZE), (x1 / SIZE, y2 / SIZE)]
        )
        for _, movement, (x1, y1, x2, y2) in mock_lanes(scenario)
    ]


class MockFrameSource:
    """Draws queues of coloured vehicles (understood by MockDetector) at `fps`."""

    LABELS = ("car", "car", "car", "motorcycle", "bus", "truck")

    def __init__(self, scenario: str = "4way", fps: float = 5.0, clock=time.monotonic) -> None:
        if scenario not in APPROACH_EDGES:
            raise ValueError(f"Mock camera scenario must be 3way or 4way, got {scenario!r}")
        self.scenario, self.fps, self.clock = scenario, fps, clock
        self.lanes = mock_lanes(scenario)
        self._t0 = clock()
        self._background = self._draw_background()

    def _draw_background(self) -> np.ndarray:
        img = np.full((SIZE, SIZE, 3), (70, 110, 70), np.uint8)
        mid = SIZE // 2
        cv2.rectangle(img, (0, mid - 3 * LANE_W), (SIZE, mid + 3 * LANE_W), (90, 90, 90), -1)
        if "north" in APPROACH_EDGES[self.scenario]:
            cv2.rectangle(img, (mid - 3 * LANE_W, 0), (mid + 3 * LANE_W, SIZE), (90, 90, 90), -1)
        else:
            cv2.rectangle(img, (mid - 3 * LANE_W, mid), (mid + 3 * LANE_W, SIZE), (90, 90, 90), -1)
        cv2.line(img, (0, mid), (CENTER_LO, mid), (230, 230, 230), 2)
        cv2.line(img, (CENTER_HI, mid), (SIZE, mid), (230, 230, 230), 2)
        return img

    def _queue_length(self, index: int, t: float) -> int:
        return max(0, int(4 + 4 * math.sin(t / 7.0 + index * 1.3) + 2 * math.sin(t / 2.3 + index)))

    def read(self) -> np.ndarray | None:
        t = self.clock() - self._t0  # the pipeline thread paces reads at target_fps
        frame = self._background.copy()
        for index, (approach, _, (x1, y1, x2, y2)) in enumerate(self.lanes):
            for k in range(self._queue_length(index, t)):
                label = self.LABELS[(index + k) % len(self.LABELS)]
                length = {"car": 24, "motorcycle": 12, "bus": 40, "truck": 34}[label]
                color = {
                    "car": (0, 200, 255),
                    "motorcycle": (255, 120, 0),
                    "bus": (60, 220, 60),
                    "truck": (200, 0, 200),
                }[label]
                offset = 6 + k * 46
                if approach == "west":
                    rect = (x2 - offset - length, y1 + 4, x2 - offset, y2 - 4)
                elif approach == "east":
                    rect = (x1 + offset, y1 + 4, x1 + offset + length, y2 - 4)
                elif approach == "north":
                    rect = (x1 + 4, y2 - offset - length, x2 - 4, y2 - offset)
                else:
                    rect = (x1 + 4, y1 + offset, x2 - 4, y1 + offset + length)
                rx1, ry1, rx2, ry2 = rect
                if min(rx1, ry1) < 0 or max(rx2, ry2) > SIZE:
                    continue
                cv2.rectangle(frame, (rx1, ry1), (rx2, ry2), color, -1)
        return frame

    def close(self) -> None:
        pass


def open_source(config: CameraConfig) -> FrameSource:
    if config.source_type == "video_file":
        return VideoFileSource(config.uri)
    if config.source_type == "rtsp":
        return RtspSource(config.uri)
    if config.source_type == "sumo_screenshot":
        return SumoScreenshotSource(config.uri)
    if config.source_type == "mock":
        return MockFrameSource(config.uri or "4way", fps=config.target_fps)
    raise ValueError(f"Unknown source type {config.source_type!r}")
