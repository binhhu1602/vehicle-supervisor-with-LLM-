"""Vehicle detector interface, a mock detector and the loader for your own model.

To use your trained model, implement `vision/custom_detector.py` (or any class with a
`detect(frame) -> list[Detection]` method) and select it with:
    detector="custom"  (camera config)  and optionally
    VISION_DETECTOR_CLASS="your.module:YourDetector"  (environment variable)
"""

from __future__ import annotations

import importlib
import os
from typing import Protocol, runtime_checkable

import cv2
import numpy as np

from vision.types import Detection

DEFAULT_CUSTOM_CLASS = "vision.custom_detector:CustomDetector"


@runtime_checkable
class VehicleDetector(Protocol):
    def detect(self, frame: np.ndarray) -> list[Detection]:
        """frame: BGR uint8 image (H, W, 3). Return one Detection per vehicle."""
        ...


class MockDetector:
    """Finds the vehicles drawn by MockFrameSource (pure-colour rectangles).

    Not a real detector: it only exists so the whole system can be demoed and tested
    without a trained model. Colours are BGR; each maps to a vehicle class.
    """

    COLORS = {"car": (0, 200, 255), "motorcycle": (255, 120, 0), "bus": (60, 220, 60), "truck": (200, 0, 200)}

    def __init__(self, confidence: float = 0.35, **_: object) -> None:
        self.confidence = confidence

    def detect(self, frame: np.ndarray) -> list[Detection]:
        detections: list[Detection] = []
        for label, color in self.COLORS.items():
            target = np.array(color, dtype=np.int16)
            mask = (np.abs(frame.astype(np.int16) - target).sum(axis=2) < 30).astype(np.uint8)
            contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for contour in contours:
                x, y, w, h = cv2.boundingRect(contour)
                if w * h >= 20:
                    detections.append(Detection(x, y, x + w, y + h, label, 0.99))
        return detections


def import_class(path: str) -> type:
    if ":" not in path:
        raise ValueError(f"Detector class must look like 'package.module:ClassName', got {path!r}")
    module_name, class_name = path.split(":", 1)
    return getattr(importlib.import_module(module_name), class_name)


def load_detector(
    kind: str, confidence: float = 0.35, options: dict | None = None, class_path: str | None = None
) -> VehicleDetector:
    """kind: 'mock' or 'custom'. Custom options (e.g. model_path) are passed to the class constructor."""
    options = dict(options or {})
    if kind == "mock":
        return MockDetector(confidence=confidence)
    if kind == "custom":
        cls = import_class(class_path or os.environ.get("VISION_DETECTOR_CLASS") or DEFAULT_CUSTOM_CLASS)
        options.setdefault("confidence", confidence)
        if os.environ.get("VISION_MODEL_PATH"):
            options.setdefault("model_path", os.environ["VISION_MODEL_PATH"])
        detector = cls(**options)
        if not isinstance(detector, VehicleDetector):
            raise TypeError(f"{cls.__name__} must define detect(frame) -> list[Detection]")
        return detector
    raise ValueError(f"Unknown detector kind {kind!r} (expected 'mock' or 'custom')")
