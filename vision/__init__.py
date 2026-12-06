"""Camera pipeline: frame source -> vehicle detector -> ROI lane counter -> CameraObservation.

The vehicle detector is pluggable (see vision/detector.py and vision/custom_detector.py):
plug your own trained model in without touching the rest of the system.
"""

from vision.types import CameraConfig, Detection, RoiConfig

__all__ = ["CameraConfig", "Detection", "RoiConfig"]
