"""Make synthetic bad weather from your good frames, so you can MEASURE how the
detector, the dehazer and the camera-health check behave. Labels are copied
unchanged (the boxes do not move).

    python vision/augment_weather.py data/images/val out_haze --weather haze --level 1.0 --labels data/labels/val
    python vision/eval_counts.py out_haze out_haze --zones zones.json --weights W.pt --dehaze off
    python vision/eval_counts.py out_haze out_haze --zones zones.json --weights W.pt --dehaze on

Weathers: haze (mist/fog), lowlight (dusk/night), rain (streaks + grey cast).
level: 0.5 mild, 1.0 medium, 1.5 heavy. These are SIMULATIONS, a stand-in until you
have real misty footage; say so in the report.
"""
from __future__ import annotations

import argparse
import os
import shutil

import cv2
import numpy as np


def add_haze(bgr: np.ndarray, level: float = 1.0, airlight: float = 0.85) -> np.ndarray:
    """Atmospheric scattering model I = J t + A (1 - t), distance larger toward the top of the frame
    (road scenes look into the distance there)."""
    h, w = bgr.shape[:2]
    depth = np.linspace(1.0, 0.15, h, dtype=np.float32)[:, None]          # top far, bottom near
    t = np.exp(-1.6 * level * depth)[..., None]
    J = bgr.astype(np.float32) / 255.0
    I = J * t + airlight * (1.0 - t)
    return np.clip(I * 255.0, 0, 255).astype(np.uint8)


def add_lowlight(bgr: np.ndarray, level: float = 1.0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    x = (bgr.astype(np.float32) / 255.0) ** (1.0 + 0.9 * level) * max(0.08, 0.6 - 0.25 * level)
    x += rng.normal(0, 0.01 * level, x.shape).astype(np.float32)
    return np.clip(x * 255.0, 0, 255).astype(np.uint8)


def add_rain(bgr: np.ndarray, level: float = 1.0, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    h, w = bgr.shape[:2]
    layer = np.zeros((h, w), np.uint8)
    for _ in range(int(350 * level * (h * w) / (640 * 360))):
        x, y = int(rng.integers(0, w)), int(rng.integers(0, h))
        ln = int(rng.integers(max(4, h // 40), max(6, h // 14)))
        cv2.line(layer, (x, y), (x + ln // 5, y + ln), 200, 1)
    layer = cv2.GaussianBlur(layer, (3, 3), 0).astype(np.float32) / 255.0
    base = bgr.astype(np.float32) * (1.0 - 0.18 * level) + 18.0 * level      # greyer, a little darker
    out = base * (1 - 0.6 * layer[..., None]) + 220.0 * 0.6 * layer[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


def degrade(bgr: np.ndarray, weather: str, level: float = 1.0, seed: int = 0) -> np.ndarray:
    if weather in ("none", "", None):
        return bgr
    if weather == "haze":
        return add_haze(bgr, level)
    if weather == "lowlight":
        return add_lowlight(bgr, level, seed)
    if weather == "rain":
        return add_rain(bgr, level, seed)
    raise ValueError("weather must be none, haze, lowlight or rain")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("images")
    ap.add_argument("out")
    ap.add_argument("--weather", required=True, choices=["haze", "lowlight", "rain"])
    ap.add_argument("--level", type=float, default=1.0)
    ap.add_argument("--labels", default=None, help="folder with the .txt labels to copy next to the images")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    n = 0
    for i, name in enumerate(sorted(os.listdir(a.images))):
        stem, ext = os.path.splitext(name)
        src = os.path.join(a.images, name)
        if ext.lower() in (".jpg", ".jpeg", ".png"):
            cv2.imwrite(os.path.join(a.out, name), degrade(cv2.imread(src), a.weather, a.level, i))
            n += 1
        elif ext.lower() == ".txt":
            shutil.copy(src, os.path.join(a.out, name))
    if a.labels:
        for name in os.listdir(a.labels):
            if name.endswith(".txt"):
                shutil.copy(os.path.join(a.labels, name), os.path.join(a.out, name))
    print(f"wrote {n} {a.weather} frames (level {a.level}) to {a.out}")
