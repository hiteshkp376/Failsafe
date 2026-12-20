"""Detector wrapper (UVH-26 / BMD-45 weights, then YOUR fine-tuned weights).

UNTESTED HERE: ultralytics is not installed in this workspace and there is no
network. Check this on a laptop that has it:   pip install ultralytics

Do this once, then keep the result in class_map.json:
    from ultralytics import YOLO; print(YOLO("weights.pt").names)
and map every class name to one of: two_wheeler, three_wheeler, car, bus_truck, other.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))


def load_class_map(path: str = os.path.join(HERE, "class_map.json")) -> Dict[str, str]:
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        return {k.lower(): v for k, v in json.load(f).items()}


class Detector:
    def __init__(self, weights: str, conf: float = 0.25, class_map: Dict[str, str] = None):
        from ultralytics import YOLO           # imported late on purpose
        self.model = YOLO(weights)
        self.conf = conf
        self.class_map = class_map if class_map is not None else load_class_map()
        self.unmapped = set()
        for n in self.model.names.values():
            if n.lower() not in self.class_map:
                self.unmapped.add(n)
        if self.unmapped:
            print('WARNING: classes not in class_map.json (they will be ignored):', sorted(self.unmapped))

    def detect(self, frame) -> List[dict]:
        res = self.model.predict(frame, conf=self.conf, verbose=False)[0]
        out = []
        for b in res.boxes:
            name = self.model.names[int(b.cls)].lower()
            x1, y1, x2, y2 = [float(v) for v in b.xyxy[0]]
            out.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2,
                        "cls": self.class_map.get(name, "other"), "conf": float(b.conf)})
        return out
