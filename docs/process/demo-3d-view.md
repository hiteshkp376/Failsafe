# FailSafe Signal 3D view (25 Dec 2026)

> **Repo status:** the 3D code described here (`failsafe/world3d.py`, `sim3d.py`, `app3d.py`, `attach3d.py`, `run_3d.py`, `web/3d/`, `tools3d/`, `tests/test_3d.py`) is on Hitesh's laptop and is **not in this repo yet**.

Package: `FailSafe-3D.zip` (own folder, does not replace the v4 demo). Backup: `FailSafe-3D-offline.html`, runs the same Python inside the browser with no internet.

## Run
- `python run_3d.py`: 3D view at http://localhost:8010, phone page at http://LAPTOP-IP:8010/phone (AMB-101 / 4821, CVY-01 / 5150)
- `--serial COM5`: also sends J2 to the lamp board
- `--attach http://localhost:8000`: shows an already running run_demo.py

## What it is
- Built on the GitHub repo as of commit df51436 (22 Dec). That repo does not hold the v4 dashboard, SUMO, five classes or convoy approval, so those were not reused.
- Existing files are unchanged. New: `failsafe/world3d.py`, `sim3d.py`, `app3d.py`, `attach3d.py`, `run_3d.py`, `web/3d/`, `tools3d/`, `tests/test_3d.py`.
- Three signalled junctions in a row, each with a roundabout, traffic clockwise. J2 has all the hardware drawn. Every car is moved by Python.
- Five ambulance classes, CM convoy with approval (route J2 north to J3), ambulance beats convoy, wrong-way rider check.
- Wrong-way: found from direction of travel only. The entry he rides towards is held on red (this also holds the opposite road, since the safe controller has two phases). Not seen when camera and radar are both dead.

## Look (second version, 25 Dec, early morning)
- Rebuilt to look realistic: textured road, physical sky and shadows, proper vehicle bodies, Indian shop-house street, rain with wet road. Python side unchanged.
- Hardware is at real size in a roadside cabinet; laptop and phones are in a control booth. The oversized tables, glowing rings and pulses are gone.
- Picture detail has three levels (High, Medium, Fast) and drops by itself on a slow laptop.
- Some models and textures are CC BY: keep `CREDITS_3D.md` with the project. Shop names and number plates are invented; the street is not a real place.

## Tested
- 94 tests pass (82 old, 12 new). 40 mixed ambulance, convoy and wrong-way runs over 8 seeds: no conflicting greens, every wrong-way rider found.
- All buttons clicked in Chrome on Linux. Offline file tested with the network off.
- Board link tested with a pretend serial board only.

## Not tested
- Smoothness on a real graphics chip (built on a machine without one). Windows laptop, a real phone over the hotspot, a real Arduino or STM32, and `--attach` with v4 or SUMO.

## Do not claim
- Delay or queue numbers from this view. The traffic, camera, radar and battery are simulated.
- One camera and one radar per approach are drawn; the project docs do not fix the number.
