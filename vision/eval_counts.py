"""The number the controller actually cares about: how wrong is the vehicle
COUNT per approach zone?  mAP says how good the boxes are; this says how good
the queue estimate is. Report both, BEFORE and AFTER fine-tuning.

    python vision/eval_counts.py data/images/val data/labels/val --zones zones.json --weights W.pt
    (run once with the pretrained weights, once with your fine-tuned weights)

Ground truth = your corrected label files. Prints, per zone and overall:
  MAE (average miss in vehicles), % of frames within +-1 vehicle, bias (+ = over-counts)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Callable, Dict, List

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vision.classes import CLASSES  # noqa: E402
from vision.zone_counts import Zone, point_in_polygon  # noqa: E402

IMG_EXT = (".jpg", ".jpeg", ".png")


def read_labels(path: str, w: int, h: int) -> List[dict]:
    dets = []
    if not os.path.exists(path):
        return dets
    for line in open(path):
        p = line.split()
        if len(p) != 5:
            continue
        c, cx, cy, bw, bh = int(p[0]), *map(float, p[1:])
        dets.append({"x1": (cx - bw / 2) * w, "y1": (cy - bh / 2) * h, "x2": (cx + bw / 2) * w,
                     "y2": (cy + bh / 2) * h, "cls": CLASSES[c], "conf": 1.0})
    return dets


def zone_count(dets: List[dict], zone: Zone) -> int:
    return sum(1 for d in dets if point_in_polygon(((d["x1"] + d["x2"]) / 2.0, d["y2"]), zone.polygon))


def evaluate(img_dir: str, lbl_dir: str, zones: List[Zone], detect: Callable, read_image: Callable) -> Dict[str, dict]:
    errs: Dict[str, List[int]] = {f"{z.junction}-{z.approach}": [] for z in zones}
    for name in sorted(os.listdir(img_dir)):
        if not name.lower().endswith(IMG_EXT):
            continue
        img = read_image(os.path.join(img_dir, name))
        h, w = img.shape[:2]
        truth = read_labels(os.path.join(lbl_dir, os.path.splitext(name)[0] + ".txt"), w, h)
        pred = detect(img)
        for z in zones:
            errs[f"{z.junction}-{z.approach}"].append(zone_count(pred, z) - zone_count(truth, z))
    out = {}
    allv = []
    for k, v in errs.items():
        if v:
            allv += v
            out[k] = _stats(v)
    out["ALL"] = _stats(allv) if allv else {}
    return out


def _stats(v: List[int]) -> dict:
    n = len(v)
    return {"frames": n, "mae": round(sum(abs(x) for x in v) / n, 2),
            "within_1_pct": round(100.0 * sum(1 for x in v if abs(x) <= 1) / n, 1),
            "bias": round(sum(v) / n, 2)}


if __name__ == "__main__":
    import cv2
    from vision.detector import Detector

    ap = argparse.ArgumentParser()
    ap.add_argument("images")
    ap.add_argument("labels")
    ap.add_argument("--zones", required=True)
    ap.add_argument("--weights", required=True)
    ap.add_argument("--weather", default="none", choices=["none", "haze", "lowlight", "rain"],
                    help="degrade each frame first (use for already-clear frames; skip it if the folder is already degraded)")
    ap.add_argument("--level", type=float, default=1.0)
    ap.add_argument("--dehaze", default="off", choices=["off", "on", "auto"])
    a = ap.parse_args()
    zones = [Zone(z["junction"], z["approach"], [tuple(p) for p in z["polygon"]]) for z in json.load(open(a.zones))]
    from vision.augment_weather import degrade
    from vision.dehaze import Dehazer
    det = Detector(a.weights)
    dz = Dehazer(a.dehaze)
    detect = lambda img: det.detect(dz.process(degrade(img, a.weather, a.level))[0])
    print(f"weather={a.weather} level={a.level} dehaze={a.dehaze}")
    for k, v in evaluate(a.images, a.labels, zones, detect, cv2.imread).items():
        print(k, v)
