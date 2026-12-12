"""Data types shared by the camera pipeline (README_DOAN.md, section 5.3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

SourceType = Literal["video_file", "rtsp", "sumo_screenshot", "mock"]
Anchor = Literal["bottom_center", "center"]


@dataclass(frozen=True)
class Detection:
    """One detected vehicle, bounding box in pixel coordinates (x1, y1) top-left, (x2, y2) bottom-right."""

    x1: float
    y1: float
    x2: float
    y2: float
    label: str = "car"
    confidence: float = 1.0
    track_id: int | None = None

    @property
    def area(self) -> float:
        return max(0.0, self.x2 - self.x1) * max(0.0, self.y2 - self.y1)

    def anchor_point(self, anchor: Anchor) -> tuple[float, float]:
        cx = (self.x1 + self.x2) / 2
        return (cx, self.y2) if anchor == "bottom_center" else (cx, (self.y1 + self.y2) / 2)


@dataclass
class RoiConfig:
    movement_id: str
    polygon: list[tuple[float, float]]  # normalized 0..1 (x, y), at least 3 points

    def __post_init__(self) -> None:
        if len(self.polygon) < 3:
            raise ValueError(f"ROI for {self.movement_id} needs at least 3 points")
        for x, y in self.polygon:
            if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
                raise ValueError(f"ROI for {self.movement_id} must use normalized 0..1 coordinates")


@dataclass
class CameraConfig:
    camera_id: str
    source_type: SourceType
    uri: str = ""  # file path, RTSP URL, SUMO view id, or mock scenario ("4way"/"3way")
    rois: list[RoiConfig] = field(default_factory=list)
    detector: Literal["mock", "custom"] = "mock"
    detector_options: dict = field(default_factory=dict)
    target_fps: float = 5.0
    confidence: float = 0.35
    anchor: Anchor = "bottom_center"  # which point of a box decides its ROI
    stale_seconds: float = 3.0  # no new frame for this long -> status "offline"
    # Optional, see vision/line_counter.py and vision/stabilizer.py. When left empty they are read from
    # detector_options["count_lines"] / detector_options["stabilize"], so they can be set from the Cameras page.
    count_lines: dict[str, list[tuple[float, float]]] = field(default_factory=dict)  # movement -> 2 points, 0..1
    stabilize: bool | str = False  # True: first frame is the reference; str: reference image the ROIs were drawn on
