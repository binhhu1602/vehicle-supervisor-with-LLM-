"""Camera shake / drift compensation for hand-held or swaying cameras.

The ROIs and counting lines are drawn on one reference image. For every new frame the Stabilizer
estimates the homography frame -> reference from SIFT matches on the background (vehicle boxes are
masked out, RANSAC drops whatever else moves), so detections can be mapped into reference
coordinates before they are assigned to ROIs and lines. If a frame cannot be matched, the last good
homography is kept.

Measured on a 1080p hand-held video (IMG_9472): every frame matched, ~25 ms per frame on the CPU with the
defaults (SIFT, 1000 features on a 1/3-size image, brute-force matching); within 1.3 px of SIFT at half size
with 2000 features (45 ms). FLANN matching was slower here than brute force.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import cv2
import numpy as np


def load_reference(path: str | Path, repo_root: Path) -> np.ndarray:
    """Read a reference image; relative paths are tried from the working directory, then the repo root."""
    p = Path(path).expanduser()
    if not p.is_absolute() and not p.exists():
        p = repo_root / p
    image = cv2.imread(str(p))
    if image is None:
        raise FileNotFoundError(f"Stabilizer reference image not found or unreadable: {p}")
    return image


def warp_points(points: Iterable[tuple[float, float]], H: np.ndarray) -> list[tuple[float, float]]:
    pts = np.asarray(list(points), np.float32).reshape(-1, 1, 2)
    if len(pts) == 0:
        return []
    return [(float(x), float(y)) for x, y in cv2.perspectiveTransform(pts, H).reshape(-1, 2)]


class Stabilizer:
    """update(frame, boxes) -> 3x3 homography mapping this frame's pixels to the reference's pixels.

    reference: the image the ROIs / lines were drawn on (resized to the frame size if it differs).
    None: the first frame passed to update() becomes the reference.
    """

    def __init__(
        self,
        reference: np.ndarray | None = None,
        scale: float = 1 / 3,
        min_inliers: int = 30,
        n_features: int = 1000,
    ) -> None:
        self.scale = float(scale)
        self.min_inliers = int(min_inliers)
        self.sift = cv2.SIFT_create(nfeatures=n_features)
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        self._S = np.diag([self.scale, self.scale, 1.0])
        self._S_inv = np.linalg.inv(self._S)
        self._reference = reference
        self._ref_kp = None
        self._ref_desc = None
        self._ref_size: tuple[int, int] | None = None
        self.H = np.eye(3)  # last good frame -> reference
        self.matched = 0
        self.failed = 0
        self.last_inliers = 0

    def _gray(self, image: np.ndarray) -> np.ndarray:
        small = cv2.resize(image, None, fx=self.scale, fy=self.scale, interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) if small.ndim == 3 else small

    def _set_reference(self, image: np.ndarray, size: tuple[int, int]) -> None:
        w, h = size
        if image.shape[1] != w or image.shape[0] != h:
            image = cv2.resize(image, (w, h), interpolation=cv2.INTER_AREA)
        self._ref_kp, self._ref_desc = self.sift.detectAndCompute(self._gray(image), None)
        self._ref_size = size
        self._reference = None  # keypoints are all we need from now on

    def update(self, frame: np.ndarray, boxes: Iterable[tuple[float, float, float, float]] = ()) -> np.ndarray:
        h, w = frame.shape[:2]
        if self._ref_size != (w, h):
            self._set_reference(self._reference if self._reference is not None else frame, (w, h))
        gray = self._gray(frame)
        mask = np.full(gray.shape, 255, np.uint8)
        s = self.scale
        for x1, y1, x2, y2 in boxes:
            mask[max(int(y1 * s) - 2, 0) : int(y2 * s) + 3, max(int(x1 * s) - 2, 0) : int(x2 * s) + 3] = 0
        kp, desc = self.sift.detectAndCompute(gray, mask)
        H = None
        if desc is not None and self._ref_desc is not None and len(kp) >= 8 and len(self._ref_kp) >= 8:
            pairs = self.matcher.knnMatch(desc, self._ref_desc, k=2)
            good = [m for m, n in (p for p in pairs if len(p) == 2) if m.distance < 0.75 * n.distance]
            if len(good) >= self.min_inliers:
                src = np.float32([kp[m.queryIdx].pt for m in good])
                dst = np.float32([self._ref_kp[m.trainIdx].pt for m in good])
                Hs, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 2.0)
                if Hs is not None and int(inliers.sum()) >= self.min_inliers:
                    H = self._S_inv @ Hs @ self._S
                    self.last_inliers = int(inliers.sum())
        if H is None:
            self.failed += 1
        else:
            self.matched += 1
            self.H = H
        return self.H
