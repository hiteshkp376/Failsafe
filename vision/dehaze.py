"""Dehazing for misty frames: dark channel prior (He et al.), classical, no weights.

Why classical: nothing to download, runs on CPU in a fraction of a second at detector
size, and the same code is testable here. A learned dehazer (e.g. AOD-Net) can be plugged
in through Dehazer(custom=fn) but needs weights I could not fetch here.

It is applied ONLY when the haze score is high (auto mode), because dehazing a clear
frame can only hurt. Whether dehazing actually helps the detector on YOUR footage is
something to MEASURE (python vision/eval_counts.py ... --weather haze --dehaze off / on /
auto) and not assume. Frames that needed dehazing are treated as weaker evidence:
pipeline.py caps their camera confidence so the ladder leans on radar.
"""
from __future__ import annotations

from typing import Callable, Optional, Tuple

import cv2
import numpy as np


def dark_channel(img: np.ndarray, size: int = 15) -> np.ndarray:
    """img float32 HxWx3 in 0..1 -> HxW"""
    m = np.min(img, axis=2)
    return cv2.erode(m, cv2.getStructuringElement(cv2.MORPH_RECT, (size, size)))


def haze_score(bgr: np.ndarray) -> float:
    """0..1, mean dark channel on a small copy. Clear daytime road scenes sit low; mist and
    fog lift every pixel toward grey-white so the score rises. Night frames stay low (dark).
    Threshold 0.30 is a STARTING GUESS: check it on your clear, dusk and misty frames."""
    h, w = bgr.shape[:2]
    s = 160.0 / max(h, w)
    small = cv2.resize(bgr, (max(8, int(w * s)), max(8, int(h * s))), interpolation=cv2.INTER_AREA)
    return float(dark_channel(small.astype(np.float32) / 255.0, 7).mean())


def _guided_filter(guide: np.ndarray, src: np.ndarray, r: int, eps: float) -> np.ndarray:
    k = (2 * r + 1, 2 * r + 1)
    mean_i = cv2.boxFilter(guide, -1, k)
    mean_p = cv2.boxFilter(src, -1, k)
    cov_ip = cv2.boxFilter(guide * src, -1, k) - mean_i * mean_p
    var_i = cv2.boxFilter(guide * guide, -1, k) - mean_i * mean_i
    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i
    return cv2.boxFilter(a, -1, k) * guide + cv2.boxFilter(b, -1, k)


def dehaze_dcp(bgr: np.ndarray, size: int = 15, omega: float = 0.9, t0: float = 0.25,
               work_side: int = 640) -> np.ndarray:
    h, w = bgr.shape[:2]
    s = min(1.0, work_side / float(max(h, w)))
    small = cv2.resize(bgr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else bgr
    I = small.astype(np.float32) / 255.0
    dark = dark_channel(I, size)
    # atmospheric light: brightest pixel among the haziest 0.1 % of the dark channel
    n = max(1, int(dark.size * 0.001))
    idx = np.argpartition(dark.ravel(), -n)[-n:]
    cand = I.reshape(-1, 3)[idx]
    A = cand[np.argmax(cand.sum(axis=1))]
    A = np.clip(A, 0.5, 1.0)
    t = 1.0 - omega * dark_channel(I / A, size)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
    t = np.clip(_guided_filter(gray, t.astype(np.float32), 40, 1e-3), t0, 1.0)
    if s < 1:
        t = cv2.resize(t, (w, h), interpolation=cv2.INTER_LINEAR)
    full = bgr.astype(np.float32) / 255.0
    J = (full - A) / t[..., None] + A
    return np.clip(J * 255.0, 0, 255).astype(np.uint8)


class Dehazer:
    """mode: 'off' | 'on' | 'auto' (apply only when haze_score >= thr)."""

    def __init__(self, mode: str = "auto", thr: float = 0.30,
                 custom: Optional[Callable[[np.ndarray], np.ndarray]] = None):
        if mode not in ("off", "on", "auto"):
            raise ValueError("mode must be off, on or auto")
        self.mode, self.thr, self.fn = mode, thr, custom or dehaze_dcp

    def process(self, bgr: np.ndarray) -> Tuple[np.ndarray, bool, float]:
        score = haze_score(bgr)
        if self.mode == "off" or (self.mode == "auto" and score < self.thr):
            return bgr, False, score
        return self.fn(bgr), True, score
