"""Count vehicles crossing a line, per movement (traffic flow), using tracker ids.

Each movement may have one counting line (two normalized points across its lanes). A vehicle is
counted once when the anchor point of its box (bottom-centre by default: where it touches the road)
moves across the line segment. Only vehicles inside that movement's ROI are counted, so the ROI
should cover the travel lanes only: bikes parked on the pavement next to the line are then ignored.

The class of a counted vehicle is a confidence-weighted vote over every frame of its track, not the
class at the crossing frame: a truck seen as "bus" for one frame is still counted as a truck.

Needs detections with track_id (CustomDetector with track=True). Detections without an id are ignored.
Coordinates passed to update() must be in the frame the lines and ROIs were drawn on (after
stabilisation, if any).
"""

from __future__ import annotations

import time
from collections import Counter, deque
from collections.abc import Callable

from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from vision.types import Anchor, Detection, RoiConfig

Line = list[tuple[float, float]]


def validate_lines(lines: dict) -> dict[str, Line]:
    """{movement_id: [[x1, y1], [x2, y2]]} with normalized 0..1 coordinates."""
    out: dict[str, Line] = {}
    for movement_id, points in (lines or {}).items():
        if len(points) != 2:
            raise ValueError(f"Counting line for {movement_id} needs exactly 2 points")
        pts = [(float(x), float(y)) for x, y in points]
        if not all(0.0 <= v <= 1.0 for p in pts for v in p):
            raise ValueError(f"Counting line for {movement_id} must use normalized 0..1 coordinates")
        if pts[0] == pts[1]:
            raise ValueError(f"Counting line for {movement_id} has two identical points")
        out[str(movement_id)] = pts
    return out


def _side(p, a, b) -> float:
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def crosses(p, q, a, b) -> bool:
    """True if the move p -> q crosses the segment a-b. A point exactly on the line counts as being on its
    non-negative side, so a vehicle that stops on the line is counted once, not twice."""
    if (_side(p, a, b) >= 0) == (_side(q, a, b) >= 0):
        return False
    sa, sb = _side(a, p, q), _side(b, p, q)
    return not ((sa > 0 and sb > 0) or (sa < 0 and sb < 0))


class LineCounter:
    def __init__(
        self,
        lines: dict[str, Line],
        rois: list[RoiConfig],
        anchor: Anchor = "bottom_center",
        flow_window_s: float = 60.0,
        forget_after_s: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.lines = validate_lines(lines)
        self.rois = rois
        self.anchor = anchor
        self.flow_window_s = float(flow_window_s)
        self.forget_after_s = float(forget_after_s)
        self.clock = clock
        self._size: tuple[int, int] | None = None
        self._px_lines: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {}
        self._zones: dict[str, Polygon | None] = {}
        self._last: dict[int, tuple[tuple[float, float], float]] = {}  # track -> (anchor, seen at)
        self._votes: dict[int, Counter] = {}
        self._counted: dict[str, list[int]] = {m: [] for m in self.lines}  # movement -> counted track ids
        self._counted_set: dict[str, set[int]] = {m: set() for m in self.lines}
        self._live: dict[str, set[int]] = {m: set() for m in self.lines}  # counted, track still active
        self._frozen: dict[str, Counter] = {m: Counter() for m in self.lines}  # counted, track ended: final class
        self._times: dict[str, deque[float]] = {m: deque() for m in self.lines}
        self.started_at = self.clock()

    def _prepare(self, width: int, height: int) -> None:
        if self._size == (width, height):
            return
        self._size = (width, height)
        self._px_lines = {
            m: ((a[0] * width, a[1] * height), (b[0] * width, b[1] * height)) for m, (a, b) in self.lines.items()
        }
        for m in self.lines:
            polys = [
                Polygon([(x * width, y * height) for x, y in r.polygon]).buffer(0)
                for r in self.rois
                if r.movement_id == m
            ]
            self._zones[m] = unary_union(polys) if polys else None  # no ROI: count the whole line

    def pixel_lines(self, width: int, height: int) -> dict[str, tuple[tuple[float, float], tuple[float, float]]]:
        self._prepare(width, height)
        return dict(self._px_lines)

    def label_of(self, track_id: int, default: str = "car") -> str:
        votes = self._votes.get(track_id)
        return votes.most_common(1)[0][0] if votes else default

    def update(self, detections: list[Detection], width: int, height: int) -> list[tuple[str, int]]:
        """Feed one frame; returns the (movement_id, track_id) pairs counted in this frame."""
        self._prepare(width, height)
        now = self.clock()
        new: list[tuple[str, int]] = []
        for det in detections:
            if det.track_id is None:
                continue
            tid = int(det.track_id)
            self._votes.setdefault(tid, Counter())[det.label] += det.confidence
            point = det.anchor_point(self.anchor)
            previous = self._last.get(tid)
            self._last[tid] = (point, now)
            if previous is None:
                continue
            prev = previous[0]
            for m, (a, b) in self._px_lines.items():
                if tid in self._counted_set[m]:
                    continue
                zone = self._zones.get(m)
                if zone is not None and not (zone.covers(Point(prev)) or zone.covers(Point(point))):
                    continue
                if crosses(prev, point, a, b):
                    self._counted[m].append(tid)
                    self._counted_set[m].add(tid)
                    self._live[m].add(tid)
                    self._times[m].append(now)
                    new.append((m, tid))
        stale = [t for t, (_, seen) in self._last.items() if now - seen > self.forget_after_s]
        for t in stale:  # track ended: fix its class and drop its votes
            del self._last[t]
            label = self.label_of(t)
            for m in self.lines:
                if t in self._live[m]:
                    self._live[m].discard(t)
                    self._frozen[m][label] += 1
            self._votes.pop(t, None)
        return new

    def summary(self) -> dict[str, dict]:
        """Per movement: line_count (since start), line_classes (voted), flow_per_min (last flow_window_s)."""
        now = self.clock()
        out = {}
        for m, ids in self._counted.items():
            times = self._times[m]
            while times and now - times[0] > self.flow_window_s:
                times.popleft()
            window = min(self.flow_window_s, max(now - self.started_at, 1e-9))
            out[m] = {
                "line_count": len(ids),
                "line_classes": dict(self._frozen[m] + Counter(self.label_of(t) for t in self._live[m])),
                "flow_per_min": round(len(times) * 60.0 / window, 1) if window >= 1.0 else 0.0,
            }
        return out
