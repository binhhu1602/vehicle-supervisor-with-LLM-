"""Quick check of a detector on an image or video:

    python -m vision.check_detector path/to/image.jpg [--detector custom] [--out annotated.jpg]

Prints the detections of the first frame and writes an annotated image.
"""

import argparse
import sys

import cv2

from vision.detector import load_detector


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("path", help="image or video file")
    parser.add_argument("--detector", default="custom", choices=("custom", "mock"))
    parser.add_argument("--confidence", type=float, default=0.35)
    parser.add_argument("--out", default="detections.jpg")
    args = parser.parse_args()

    frame = cv2.imread(args.path)
    if frame is None:
        cap = cv2.VideoCapture(args.path)
        ok, frame = cap.read()
        cap.release()
        if not ok:
            print(f"Cannot read an image or video frame from {args.path}", file=sys.stderr)
            return 1
    detector = load_detector(args.detector, args.confidence)
    detections = detector.detect(frame)
    for det in detections:
        print(f"{det.label:<12} conf={det.confidence:.2f} box=({det.x1:.0f},{det.y1:.0f},{det.x2:.0f},{det.y2:.0f})")
        cv2.rectangle(frame, (int(det.x1), int(det.y1)), (int(det.x2), int(det.y2)), (0, 0, 255), 2)
    cv2.imwrite(args.out, frame)
    print(f"{len(detections)} detections, annotated frame written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
