"""Pull one frame every N seconds from a video, for labelling.

    python vision/extract_frames.py clip.mp4 frames/ --every 2
Aim for about 300 frames across different light (day, dusk) and traffic.
"""
import argparse
import os

import cv2

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("outdir")
ap.add_argument("--every", type=float, default=2.0, help="seconds between frames")
a = ap.parse_args()
os.makedirs(a.outdir, exist_ok=True)
cap = cv2.VideoCapture(a.video)
fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
step = max(1, int(round(fps * a.every)))
i = n = 0
while True:
    ok, frame = cap.read()
    if not ok:
        break
    if i % step == 0:
        cv2.imwrite(os.path.join(a.outdir, f"f{n:05d}.jpg"), frame)
        n += 1
    i += 1
print(f"wrote {n} frames to {a.outdir}")
