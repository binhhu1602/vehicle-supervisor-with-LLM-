"""PLUG YOUR TRAINED MODEL IN HERE.

This is the only file you need to edit to use your own vehicle detection model.
The rest of the system (ROI counting, occupancy estimate, annotated stream, LLM
tools, dashboard) already works with whatever this class returns.

Contract
--------
- `__init__(self, model_path=None, confidence=0.35, **options)`
  `model_path` comes from the VISION_MODEL_PATH environment variable or the camera's
  `detector_options`; `confidence` from the camera config.
- `detect(self, frame) -> list[Detection]`
  `frame` is a BGR uint8 numpy array (H, W, 3) as returned by OpenCV.
  Return one `Detection(x1, y1, x2, y2, label, confidence, track_id=None)` per vehicle,
  in PIXEL coordinates of `frame`. `label` is free text (e.g. "car", "motorcycle",
  "bus", "truck", "ambulance"); labels are counted per lane in CameraObservation.classes.
- Called from the camera thread, one frame at a time; it may be slow (the pipeline
  drops frames to keep up). Load the model once in __init__.

Enable it
---------
1. Implement the class below (or put your class anywhere and set
   VISION_DETECTOR_CLASS="your_package.your_module:YourClass").
2. Set VISION_MODEL_PATH=path/to/weights in .env (do not commit weights).
3. In the web UI (Cameras page) choose detector "custom" for the camera.
4. Check it:  python -m vision.check_detector path/to/image_or_video
"""

from __future__ import annotations

import numpy as np

from vision.types import Detection


class CustomDetector:
    def __init__(self, model_path: str | None = None, confidence: float = 0.35, **options) -> None:
        self.model_path = model_path
        self.confidence = confidence
        self.options = options
        raise NotImplementedError(
            "vision/custom_detector.py: load your trained model here "
            "(or set VISION_DETECTOR_CLASS to your own class). See the module docstring."
        )

    def detect(self, frame: np.ndarray) -> list[Detection]:
        raise NotImplementedError("Return a list of Detection in pixel coordinates.")
