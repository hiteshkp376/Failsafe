"""Turn detector output into the Vision -> controller message.

Pure Python (no OpenCV needed) except camera_health(), so it is easy to test.
Detections look like {"x1","y1","x2","y2","cls","conf"} in pixels.
A vehicle is "in" a zone when the bottom-centre of its box (where its wheels
meet the road) is inside the zone polygon.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from failsafe.contracts import VisionCount  # noqa: E402

Point = Tuple[float, float]


@dataclass
class Zone:
    junction: str
    approach: str
    polygon: List[Point]          # pixel coordinates, drawn on the road of that approach


def point_in_polygon(p: Point, poly: Sequence[Point]) -> bool:
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            if x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def polygon_area(poly: Sequence[Point]) -> float:
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def count_zones(detections: List[dict], zones: List[Zone], t_ms: int,
                empty_confidence: float = 0.8) -> List[VisionCount]:
    out = []
    for z in zones:
        area = max(polygon_area(z.polygon), 1.0)
        hits = [d for d in detections
                if point_in_polygon(((d["x1"] + d["x2"]) / 2.0, d["y2"]), z.polygon)]
        covered = sum(max(0.0, d["x2"] - d["x1"]) * max(0.0, d["y2"] - d["y1"]) for d in hits)
        conf = sum(d["conf"] for d in hits) / len(hits) if hits else empty_confidence
        out.append(VisionCount(z.junction, z.approach, t_ms, len(hits),
                               round(min(1.0, covered / area), 3), round(min(1.0, max(0.0, conf)), 3)))
    return out


def camera_health(gray) -> float:
    """Confidence 0..1 that the camera can see. `gray` is a 2-D uint8 numpy array.

    Dark frame (night, covered lens) or no detail (heavy rain / fog / smeared
    lens) lowers it. THRESHOLDS ARE STARTING GUESSES: tune them on your own
    footage (rain clip, night clip) and write the values you chose in the report.
    """
    import cv2
    mean = float(gray.mean())
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if mean < 20 or sharp < 10:
        return 0.0
    if mean < 50 or sharp < 60:
        return 0.5
    return 0.9
