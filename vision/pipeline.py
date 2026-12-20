"""One object that does the whole vision chain for a frame:

   frame -> haze score -> (dehaze if needed) -> camera health -> detector
         -> tracker -> per-zone count and queued -> VisionCount messages

`detect` is any function frame -> list of detections, so the chain is testable with a
fake detector and runs with the real one (vision.detector.Detector(...).detect).
"""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Tuple

import cv2

from failsafe.contracts import VisionCount
from vision.dehaze import Dehazer
from vision.tracker import IoUTracker, zone_stats
from vision.zone_counts import Zone, camera_health, count_zones

HAZE_CONF_CAP = 0.65       # a frame that needed dehazing is weaker evidence: below the 0.7 "healthy" line


class VisionPipeline:
    def __init__(self, detect: Callable, zones: List[Zone], dehaze_mode: str = "auto",
                 dehaze_thr: float = 0.30, tracker: Optional[IoUTracker] = None):
        self.detect = detect
        self.zones = zones
        self.dehazer = Dehazer(dehaze_mode, dehaze_thr)
        self.tracker = tracker or IoUTracker()
        self.last: Dict = {}

    def process(self, frame, t_s: float) -> Dict:
        img, applied, haze = self.dehazer.process(frame)
        health = camera_health(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        if applied:
            health = min(health, HAZE_CONF_CAP)
        dets = self.detect(img) if health > 0.0 else []       # blind frame: do not trust the detector
        self.tracker.update(dets, t_s)
        stats = zone_stats(self.tracker, self.zones, t_s)
        self.last = {"t_s": t_s, "health": health, "haze": haze, "dehazed": applied, "dets": dets, "zones": stats}
        return self.last

    def messages(self, t_ms: int) -> List[VisionCount]:
        """One VisionCount per zone from the latest frame. Empty list when the camera is blind
        (silence is the signal: the junction treats a silent feed as a blind camera)."""
        r = self.last
        if not r or r["health"] <= 0.0:
            return []
        occ = {(c.junction, c.approach): c for c in count_zones(r["dets"], self.zones, t_ms)}
        out = []
        for z in self.zones:
            st = r["zones"][(z.junction, z.approach)]
            base = occ[(z.junction, z.approach)]
            out.append(VisionCount(z.junction, z.approach, t_ms, st["count"], base.occupancy,
                                   round(min(base.confidence, r["health"]), 3), st["queued"]))
        return out
