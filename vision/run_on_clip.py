"""Run the full vision chain on a recorded clip and feed the junction live.

    python vision/run_on_clip.py clip.mp4 --weights best.pt --zones zones.json
    python vision/run_on_clip.py clip.mp4 --weights best.pt --zones zones.json --post http://localhost:8000 --dehaze auto

zones.json:  [{"junction":"J1","approach":"W","polygon":[[x,y],...]}, ...]   (draw with draw_zones.py)
Without --post it prints one VisionCount JSON per zone per second.
With --post it signs and sends them as device CAM-J1 (demo PIN in security.py).
A blind frame sends nothing; the junction then treats the camera as blind and steps down.
Runs the detector at --fps (default 5) so the tracker can follow vehicles.
UNTESTED with a real clip and weights here; the chain itself is tested with a fake detector.
"""
import argparse
import json
import os
import sys
import time
import urllib.request

import cv2

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from failsafe.security import make_headers          # noqa: E402
from vision.detector import Detector                 # noqa: E402
from vision.pipeline import VisionPipeline           # noqa: E402
from vision.zone_counts import Zone                  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("video")
ap.add_argument("--weights", required=True)
ap.add_argument("--zones", required=True)
ap.add_argument("--post", default=None)
ap.add_argument("--device", default="CAM-J1")
ap.add_argument("--pin", default="6612")
ap.add_argument("--fps", type=float, default=5.0)
ap.add_argument("--dehaze", default="auto", choices=["off", "on", "auto"])
a = ap.parse_args()

zones = [Zone(z["junction"], z["approach"], [tuple(p) for p in z["polygon"]]) for z in json.load(open(a.zones))]
pipe = VisionPipeline(Detector(a.weights).detect, zones, a.dehaze)
session = None
if a.post:
    req = urllib.request.Request(a.post + "/api/login", data=json.dumps({"driver_id": a.device, "pin": a.pin}).encode(), method="POST")
    session = json.loads(urllib.request.urlopen(req).read())

cap = cv2.VideoCapture(a.video)
vfps = cap.get(cv2.CAP_PROP_FPS) or 25.0
step = max(1, int(round(vfps / a.fps)))
i, last_sent, t0 = 0, -1.0, time.time()
while True:
    ok, frame = cap.read()
    if not ok:
        break
    if i % step == 0:
        t = i / vfps
        r = pipe.process(frame, t)
        if t - last_sent >= 1.0:                      # one message set per second of video
            last_sent = t
            for c in pipe.messages(int(t * 1000)):
                line = c.to_json()
                if a.post:
                    body = line.encode()
                    h = make_headers(session, "POST", "/api/vision", body)
                    rq = urllib.request.Request(a.post + "/api/vision", data=body, method="POST",
                                                headers={"Content-Type": "application/json", **h})
                    try:
                        urllib.request.urlopen(rq).read()
                    except Exception as e:
                        print("post failed:", e)
                else:
                    print(line)
            print(f"t={t:5.1f}s health={r['health']:.2f} haze={r['haze']:.2f} dehazed={r['dehazed']}", file=sys.stderr)
        time.sleep(max(0.0, t - (time.time() - t0)))
    i += 1
