"""Vehicle tracker: gives each vehicle an ID across frames.

Why it helps the controller:
  * a vehicle that flickers out of one detection is still counted (coasting)
  * "queued" = tracked vehicles inside the zone that have STOPPED, which is what a
    queue is; vehicles just driving through the zone are not queue
  * line counters give arrivals and departures per approach

Own implementation (IoU matching with a constant-velocity guess), pure Python, so it
is testable without a GPU and the logic is explainable. It is simpler than ByteTrack;
if you want ByteTrack, ultralytics offers it (model.track) and you can feed its IDs
into zone_stats() the same way.

Run it at about 5 frames per second. At 1 frame per second vehicles move too far
between frames for IoU matching. All thresholds are starting guesses: tune on your clip.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Sequence, Tuple

from vision.zone_counts import Zone, point_in_polygon


def iou(a: Sequence[float], b: Sequence[float]) -> float:
    ix1, iy1, ix2, iy2 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


@dataclass
class Track:
    id: int
    box: List[float]
    cls: str
    conf: float
    first_t: float
    last_t: float
    hits: int = 1
    missed: int = 0
    vx: float = 0.0
    vy: float = 0.0
    trail: Deque[Tuple[float, float, float]] = field(default_factory=lambda: deque(maxlen=60))

    @property
    def ground(self) -> Tuple[float, float]:
        return ((self.box[0] + self.box[2]) / 2.0, self.box[3])

    @property
    def height(self) -> float:
        return max(1.0, self.box[3] - self.box[1])


class IoUTracker:
    def __init__(self, iou_thr: float = 0.3, max_missed: int = 8, min_hits: int = 3,
                 present_missed: int = 3, stop_window_s: float = 2.0, stop_disp: float = 0.25):
        self.iou_thr = iou_thr
        self.max_missed = max_missed          # frames a track survives with no detection
        self.min_hits = min_hits              # detections before a track is trusted
        self.present_missed = present_missed  # still counted as present for this many missed frames
        self.stop_window_s = stop_window_s
        self.stop_disp = stop_disp            # moved less than this many box-heights = stopped
        self.tracks: List[Track] = []
        self._next = 1

    # ---------------------------------------------------------------- update
    def update(self, dets: List[dict], t: float) -> List[Track]:
        pairs = []
        for ti, tr in enumerate(self.tracks):
            dt = max(0.0, t - tr.last_t)
            pb = [tr.box[0] + tr.vx * dt, tr.box[1] + tr.vy * dt, tr.box[2] + tr.vx * dt, tr.box[3] + tr.vy * dt]
            for di, d in enumerate(dets):
                v = iou(pb, [d["x1"], d["y1"], d["x2"], d["y2"]])
                if v >= self.iou_thr and (d["cls"] == tr.cls or v >= 0.5):
                    pairs.append((v, ti, di))
        pairs.sort(reverse=True)
        used_t, used_d = set(), set()
        for v, ti, di in pairs:
            if ti in used_t or di in used_d:
                continue
            used_t.add(ti); used_d.add(di)
            self._observe(self.tracks[ti], dets[di], t)
        for ti, tr in enumerate(self.tracks):
            if ti not in used_t:
                tr.missed += 1
        for di, d in enumerate(dets):
            if di not in used_d:
                tr = Track(self._next, [d["x1"], d["y1"], d["x2"], d["y2"]], d["cls"], d["conf"], t, t)
                tr.trail.append((t, *tr.ground))
                self._next += 1
                self.tracks.append(tr)
        self.tracks = [tr for tr in self.tracks if tr.missed <= self.max_missed]
        return [tr for tr in self.tracks if tr.hits >= self.min_hits]

    def _observe(self, tr: Track, d: dict, t: float) -> None:
        old_c = ((tr.box[0] + tr.box[2]) / 2.0, (tr.box[1] + tr.box[3]) / 2.0)
        tr.box = [d["x1"], d["y1"], d["x2"], d["y2"]]
        new_c = ((tr.box[0] + tr.box[2]) / 2.0, (tr.box[1] + tr.box[3]) / 2.0)
        dt = t - tr.last_t
        if dt > 1e-6:
            tr.vx = 0.5 * tr.vx + 0.5 * (new_c[0] - old_c[0]) / dt
            tr.vy = 0.5 * tr.vy + 0.5 * (new_c[1] - old_c[1]) / dt
        tr.cls, tr.conf, tr.last_t = d["cls"], d["conf"], t
        tr.hits += 1
        tr.missed = 0
        tr.trail.append((t, *tr.ground))

    # ----------------------------------------------------------------- state
    def present(self, tr: Track) -> bool:
        return tr.hits >= self.min_hits and tr.missed <= self.present_missed

    def is_stopped(self, tr: Track, now: float) -> bool:
        """Stopped = ground point moved less than stop_disp box-heights over the last window.
        A track younger than the window is not called stopped (we do not know yet)."""
        if now - tr.first_t < self.stop_window_s - 1e-6:
            return False
        pts = [(x, y) for (tt, x, y) in tr.trail if now - tt <= self.stop_window_s + 1e-6]
        if len(pts) < 2:
            return False
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        span = max(max(xs) - min(xs), max(ys) - min(ys))
        return span / tr.height < self.stop_disp


def zone_stats(tracker: IoUTracker, zones: List[Zone], now: float) -> Dict[Tuple[str, str], dict]:
    out = {}
    for z in zones:
        inside = [tr for tr in tracker.tracks if tracker.present(tr) and point_in_polygon(tr.ground, z.polygon)]
        out[(z.junction, z.approach)] = {
            "count": len(inside),
            "queued": sum(1 for tr in inside if tracker.is_stopped(tr, now)),
            "ids": sorted(tr.id for tr in inside),
        }
    return out


class LineCounter:
    """Counts tracks whose ground point crosses a line. +1 side -> -1 side is 'out' (e.g. through the stop line)."""

    def __init__(self, p1: Tuple[float, float], p2: Tuple[float, float]):
        self.p1, self.p2 = p1, p2
        self.side: Dict[int, int] = {}
        self.n_in = 0
        self.n_out = 0

    def _sign(self, p: Tuple[float, float]) -> int:
        v = (self.p2[0] - self.p1[0]) * (p[1] - self.p1[1]) - (self.p2[1] - self.p1[1]) * (p[0] - self.p1[0])
        return 1 if v > 0 else -1

    def update(self, tracks: List[Track]) -> Tuple[int, int]:
        for tr in tracks:
            s = self._sign(tr.ground)
            prev = self.side.get(tr.id)
            if prev is not None and prev != s:
                if s < 0:
                    self.n_out += 1
                else:
                    self.n_in += 1
            self.side[tr.id] = s
        return self.n_in, self.n_out
