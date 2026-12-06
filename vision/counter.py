"""Assign detections to lane ROIs and estimate per-movement counts and occupancy."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from vision.types import Anchor, Detection, RoiConfig


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class LaneCounter:
    """Per movement: vehicle_count, classes, and
    occupancy_est = area((union of assigned boxes) ∩ ROIs) / area(ROIs) * 100.

    A box belongs to the first ROI containing its anchor point (bottom-center by default,
    where a vehicle touches the road in a perspective view; use "center" for top-down views).
    A movement may have several ROIs (one per lane); they are aggregated.
    """

    def __init__(self, rois: list[RoiConfig], anchor: Anchor = "bottom_center") -> None:
        self.rois = rois
        self.anchor = anchor
        self._cache: dict[tuple[int, int], list[tuple[str, Polygon]]] = {}

    def polygons(self, width: int, height: int) -> list[tuple[str, Polygon]]:
        key = (width, height)
        if key not in self._cache:
            self._cache[key] = [
                (roi.movement_id, Polygon([(x * width, y * height) for x, y in roi.polygon]).buffer(0))
                for roi in self.rois
            ]
        return self._cache[key]

    def assign(self, detections: list[Detection], width: int, height: int) -> list[list[Detection]]:
        polygons = self.polygons(width, height)
        per_roi: list[list[Detection]] = [[] for _ in polygons]
        for det in detections:
            point = Point(det.anchor_point(self.anchor))
            for index, (_, polygon) in enumerate(polygons):
                if polygon.covers(point):
                    per_roi[index].append(det)
                    break
        return per_roi

    def count(
        self,
        detections: list[Detection],
        width: int,
        height: int,
        camera_id: str | None = None,
        fps: float | None = None,
        status: str = "ok",
    ) -> dict:
        """Return a CameraObservation (contracts/ws_messages.schema.json#/$defs/CameraObservation)."""
        acc: dict[str, dict] = {}
        for (movement_id, polygon), dets in zip(
            self.polygons(width, height), self.assign(detections, width, height), strict=True
        ):
            entry = acc.setdefault(movement_id, {"count": 0, "classes": Counter(), "area": 0.0, "covered": 0.0})
            entry["count"] += len(dets)
            entry["classes"].update(d.label for d in dets)
            entry["area"] += polygon.area
            if dets:
                entry["covered"] += unary_union([box(d.x1, d.y1, d.x2, d.y2) for d in dets]).intersection(polygon).area
        movements = {
            movement_id: {
                "vehicle_count": entry["count"],
                "occupancy_est": round(min(100.0, 100.0 * entry["covered"] / entry["area"]), 2)
                if entry["area"]
                else 0.0,
                "classes": dict(entry["classes"]),
            }
            for movement_id, entry in acc.items()
        }
        return {
            "camera_id": camera_id,
            "captured_at": utc_now(),
            "status": status,
            "fps": None if fps is None else round(fps, 2),
            "total_detections": len(detections),
            "movements": movements,
        }
