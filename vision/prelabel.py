"""Pre-label frames with the pretrained model so you only CORRECT boxes
instead of drawing them. Writes YOLO .txt files (4 classes) next to the images.

    python vision/prelabel.py frames/ --weights UVH-26-MV-YOLOv11-S.pt

Then open frames/ + labels in CVAT or Roboflow (or LabelImg), fix mistakes, export.
Rules while correcting: box every vehicle that is moving or waiting on the road,
including partly hidden ones if you can tell what they are; do not box parked
vehicles at the kerb; do not box pedestrians.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Callable, Dict, List, Optional

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vision.classes import CLASS_INDEX, CLASSES  # noqa: E402

IMG_EXT = (".jpg", ".jpeg", ".png")


def to_yolo_lines(dets: List[dict], w: int, h: int, min_conf: float = 0.3) -> List[str]:
    lines = []
    for d in dets:
        if d["cls"] not in CLASS_INDEX or d["conf"] < min_conf:
            continue
        x1, y1, x2, y2 = max(0, d["x1"]), max(0, d["y1"]), min(w, d["x2"]), min(h, d["y2"])
        if x2 - x1 < 2 or y2 - y1 < 2:
            continue
        lines.append(f"{CLASS_INDEX[d['cls']]} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} "
                     f"{(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}")
    return lines


def prelabel_dir(img_dir: str, detect: Callable, read_image: Callable, min_conf: float = 0.3) -> int:
    n = 0
    for name in sorted(os.listdir(img_dir)):
        if not name.lower().endswith(IMG_EXT):
            continue
        img = read_image(os.path.join(img_dir, name))
        h, w = img.shape[:2]
        lines = to_yolo_lines(detect(img), w, h, min_conf)
        with open(os.path.join(img_dir, os.path.splitext(name)[0] + ".txt"), "w") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
        n += 1
    with open(os.path.join(img_dir, "classes.txt"), "w") as f:
        f.write("\n".join(CLASSES) + "\n")
    return n


if __name__ == "__main__":
    import cv2
    from vision.detector import Detector

    ap = argparse.ArgumentParser()
    ap.add_argument("frames")
    ap.add_argument("--weights", required=True)
    ap.add_argument("--min-conf", type=float, default=0.3)
    a = ap.parse_args()
    det = Detector(a.weights, conf=0.2)
    print("pre-labelled", prelabel_dir(a.frames, det.detect, cv2.imread, a.min_conf), "frames")
