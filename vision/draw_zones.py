"""Draw approach zones on one frame. Click the corners of each zone (clockwise),
press ENTER to finish a zone, ESC to save and quit.

    python vision/draw_zones.py frame.jpg --junction J1 --approach W --out zones.json
Run it again with another --approach and the same --out to add more zones.
Draw each zone on the road area where that approach's vehicles queue, from the
stop line back as far as the camera can see. Keep zones off the opposite lanes.
"""
import argparse
import json
import os

import cv2

ap = argparse.ArgumentParser()
ap.add_argument("frame")
ap.add_argument("--junction", default="J1")
ap.add_argument("--approach", required=True, choices=list("NESW"))
ap.add_argument("--out", default="zones.json")
a = ap.parse_args()

img = cv2.imread(a.frame)
pts = []


def click(ev, x, y, flags, param):
    if ev == cv2.EVENT_LBUTTONDOWN:
        pts.append([x, y])


cv2.namedWindow("zone")
cv2.setMouseCallback("zone", click)
while True:
    view = img.copy()
    for p in pts:
        cv2.circle(view, tuple(p), 4, (0, 255, 255), -1)
    if len(pts) > 1:
        cv2.polylines(view, [__import__("numpy").array(pts)], len(pts) > 2, (0, 255, 0), 2)
    cv2.imshow("zone", view)
    k = cv2.waitKey(30) & 0xFF
    if k in (13, 27):
        break
cv2.destroyAllWindows()
if len(pts) >= 3:
    zones = json.load(open(a.out)) if os.path.exists(a.out) else []
    zones = [z for z in zones if not (z["junction"] == a.junction and z["approach"] == a.approach)]
    zones.append({"junction": a.junction, "approach": a.approach, "polygon": pts})
    json.dump(zones, open(a.out, "w"), indent=1)
    print("saved", len(zones), "zone(s) to", a.out)
