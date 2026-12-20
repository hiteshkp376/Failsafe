"""Sensor models and fusion.

IMPORTANT: these are MODELS, not real sensors. The camera and radar behaviours
below are assumptions we chose so the controller can be tested against failures.
In the real system the camera numbers come from our fine-tuned detector
(vision/zone_counts.py) and the radar numbers from the radar board.

Assumptions (change them in one place, here):
  * camera ok        : count noise ~8 %           confidence 0.9
  * camera degraded  : (rain / night) noise ~30 %, 20 % of readings missing, conf 0.5
  * camera blind     : no reading                 confidence 0
  * radar ok         : sees moving vehicles well and stopped ones less well,
                       so it under-counts a queue (gain 0.8), noise ~15 %, conf 0.75
  * radar failed     : no reading                 confidence 0
"""
from __future__ import annotations

import random
from typing import Dict, Optional, Tuple

from .contracts import APPROACHES

RADAR_GAIN = 0.8          # radar under-count of stopped vehicles (assumption)
CAM_CONF = {"ok": 0.9, "degraded": 0.5, "blind": 0.0}
RADAR_CONF = {"ok": 0.75, "fail": 0.0}


class SensorSuite:
    """Camera + radar for one junction (all four approaches)."""

    def __init__(self, rng: random.Random):
        self.rng = rng
        self.camera = "ok"       # ok | degraded | blind
        self.radar = "ok"        # ok | fail

    def read(self, true_q: Dict[str, float], cam_powered: bool = True,
             radar_powered: bool = True) -> Dict[str, dict]:
        cam_state = self.camera if cam_powered else "blind"
        radar_state = self.radar if radar_powered else "fail"
        out: Dict[str, dict] = {}
        for a in APPROACHES:
            q = true_q[a]
            cam: Optional[float] = None
            if cam_state == "ok":
                cam = max(0.0, round(q * (1 + self.rng.gauss(0, 0.08))))
            elif cam_state == "degraded" and self.rng.random() > 0.2:
                cam = max(0.0, round(q * (1 + self.rng.gauss(0, 0.30))))
            rad: Optional[float] = None
            if radar_state == "ok":
                rad = max(0.0, round(q * RADAR_GAIN * (1 + self.rng.gauss(0, 0.15))))
            out[a] = {"cam": cam, "radar": rad}
        confs = {"cam": CAM_CONF[cam_state], "radar": RADAR_CONF[radar_state]}
        return {"readings": out, "conf": confs}


class Fusion:
    """Confidence-weighted fusion with a light smoothing filter."""

    def __init__(self, alpha: float = 0.5):
        self.alpha = alpha
        self.est: Dict[str, Optional[float]] = {a: None for a in APPROACHES}

    def update(self, readings: Dict[str, dict], conf: Dict[str, float]) -> Dict[str, Optional[float]]:
        for a in APPROACHES:
            parts = []
            r = readings[a]
            if r["cam"] is not None and conf["cam"] > 0:
                parts.append((r["cam"], conf["cam"]))
            if r["radar"] is not None and conf["radar"] > 0:
                parts.append((r["radar"] / RADAR_GAIN, conf["radar"]))   # calibrated
            if not parts:
                self.est[a] = None
                continue
            w = sum(c for _, c in parts)
            v = sum(x * c for x, c in parts) / w
            prev = self.est[a]
            self.est[a] = v if prev is None else self.alpha * v + (1 - self.alpha) * prev
        return dict(self.est)


def rung_for(cam_conf: float, radar_conf: float) -> Tuple[str, str]:
    """Target rung of the fallback ladder from sensor confidence.

    A: both healthy -> fused adaptive
    B: one healthy  -> adaptive with shorter greens
    C: neither      -> fixed-time plan
    (D, flashing, is decided by the safe controller, not here.)
    """
    lo, hi = min(cam_conf, radar_conf), max(cam_conf, radar_conf)
    if lo >= 0.7:
        return "A", "camera + radar healthy"
    if hi >= 0.7:
        weak = "camera" if cam_conf < radar_conf else "radar"
        return "B", f"{weak} weak, running on the other"
    return "C", "no healthy sensor, fixed-time plan"
