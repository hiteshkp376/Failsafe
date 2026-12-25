# FailSafe Signal

Team TECH BALLERS, Chennai Institute of Technology. AVISHKAAR final round (Urban Mobility and Traffic Management).

> Other systems make the signal smarter. We make it dependable.

A low-cost adaptive junction controller for Indian mixed traffic, designed for the bad day: rain, power cuts, a blinded camera, ambulance and CM-convoy movement.

## Repo layout

```
failsafe/       contracts, world, sim, sensors, controller, security, safe_controller, app, server
vision/         frames, detector wrapper, zone counts, camera health, tracker, dehaze
vision/colab/   failsafe_master.py + failsafe_finetune.ipynb (Colab fine-tune, v3)
web/            control room dashboard + driver page
firmware/       STM32 safe controller (C)
sim/            SUMO network, routes, scenarios (planned)
scripts/        run_scenarios.py and other headless runs
tests/          the pytest suite (82 tests)
docs/           plans, results, prompts, submission text
run_demo.py     starts the demo
```

Project documents are in [`docs/process/`](docs/process/). Files that are too big for git (weights, datasets, clips) are listed in [`docs/DOWNLOADS.md`](docs/DOWNLOADS.md). Team rules are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Status of this repo

Code pushed 21 Dec 2026: the demo (`run_demo.py`, `failsafe/`, `web/`, `tests/`, `scripts/`), the STM32 firmware, the vision tools and the Colab fine-tune (`vision/colab/`). That is the v1 demo (82 tests).

Documented in `docs/process/` but **not yet in this repo** (the code is on Hitesh's laptop):
- Demo v2 to v4: SUMO mode, `priority.py`, the judges' dashboard, ride comparison, pitch deck ([`demo-v2-build.md`](docs/process/demo-v2-build.md), [`demo-v4-judges.md`](docs/process/demo-v4-judges.md)).
- Demo v5: level 5 organ path with control-room approval, 123 tests (`python run_demo.py --sumo --scale 0.04`) ([`level5-organ-and-sensor-chain.md`](docs/process/level5-organ-and-sensor-chain.md)).
- The 3D view, now one offline page `FailSafe-3D-offline.html` with sensors view, radar count, convoy by metres and level 5 (45 tests) ([`demo-3d-view.md`](docs/process/demo-3d-view.md)).
- The SUMO scripts and Chennai network (to go in `sim/`).
- Vision v4 to v6: night sets, background pictures, `nightcheck`, `live_camera.py` ([`vision-training-guide.md`](docs/process/vision-training-guide.md)).

---

# Software demo

Team TECH BALLERS, Chennai Institute of Technology. AVISHKAAR final round.

A phone (the driver app) tracks an ambulance. The route and ETAs go, signed, to the
junction processors. Each processor proposes a phase; the **safe controller** (the only
thing that touches the lamps) turns signals red or green. Break sensors, cut power or crash
a processor and the ladder steps down; the lamps never show a conflict.

## Run it (nothing to install, Python 3.9+)

```
python run_demo.py
```
- Control room: http://localhost:8000/
- Driver page (phone, same Wi-Fi): the address printed in the terminal, `/driver`
- Demo logins: `AMB-101 / 4821`, `AMB-102 / 7345`, `VIP-001 / 9021`
- Works with no internet (no CDN, no map tiles).

Tests: `pip install pytest` then `python -m pytest tests` (82 tests, about 4 s).
Sanity scenarios: `python scripts/run_scenarios.py`.

## Two-minute demo (control room on the projector, driver page on the phone)

1. **Normal.** Point at the three junctions: queues, rung A, "decision" line explains each switch.
2. **Track an ambulance.** Phone: sign in, Cardiac, severity 3, source "Demo GPS slider", Start.
   Drag the slider east. The route and ETAs reach all three processors; each pre-clears
   before the ambulance arrives, holds, then hands back (watch "priority" chips and the event log).
   For a hands-free version press **Start demo trip** on the dashboard.
3. **Fair comparison.** Dashboard: press Reset, priority OFF, Start demo trip; Reset, priority ON,
   Start demo trip. Same seed and same start time; the table shows both.
4. **Break it.** Camera blind (rung A to B), then Radar fail (C, fixed-time). Power cut (camera shed,
   then radar shed, lamps stay on). Crash processor: that junction goes to flashing red within 2 s
   (rung D) and recovers through all-red when restarted.
5. **Fool it.** Security buttons: unsigned, forged, tampered, old timestamp, replay. All rejected,
   all in the audit log.
6. **Close with the honest limits** (below).

## Modules and who builds what

| Folder / file | What it is | Owner |
|---|---|---|
| `failsafe/contracts.py` | Message formats shared by everyone, UART frame codec | all |
| `failsafe/world.py`, `sim.py` | Toy traffic world, ties every module together | P1 |
| `failsafe/sensors.py`, `controller.py` | Camera/radar models, fusion, ladder, priority, adaptive logic | P1 |
| `vision/` | Frames, detector wrapper, zone counts, camera health, fine-tune script | P2 |
| `failsafe/security.py`, `app.py`, `server.py`, `web/` | Signed requests, routes, dashboard, driver page | P3 |
| `failsafe/safe_controller.py`, `serial_link.py`, `tests/test_safe_controller.py` | Reference for the STM32 firmware | P4 |
| `scripts/run_scenarios.py` | Headless runs for results | P4 / P1 |

Each module runs alone on fake data, and the contracts are the only coupling.

## Message contracts (see `failsafe/contracts.py`)

- Vision to controller: `{junction, approach, t_ms, count, occupancy, confidence}` (POST `/api/vision`, signed as device `CAM-J1`)
- Server to controller: `PriorityUpdate {request_id, seq, route, eta_s, approach, passed, severity, etype, expiry_ms, cancel, signature}`
- Controller to safe controller (UART text): `$F,<seq>,<EW|NS>,<min_green_ms>,<max_green_ms>*<XOR hex>\n`
- Safe controller report back: `L,<seq>,<state>,<phase>,<N E S W lamps>`

## Safe-controller firmware (Arduino sketch + C core)

`firmware/` holds the safe controller as portable C plus an Arduino sketch (also for an STM32
Nucleo through STM32duino). `tests/test_firmware_parity.py` runs the C code and the Python
reference on the same random inputs and requires identical lamps, so the board can only
differ from the spec in wiring, not in logic. Read `firmware/README.md` for wiring and the
bring-up steps. `python run_demo.py --serial COM5` mirrors junction J2's frames to the board
while the Python safe controller runs as a shadow, so you can compare the two.
**Compiled and smoke-tested against a mock Arduino API only. Not run on a real board.**

## Vision (your own work)
See `vision/README.md` for the full plan (datasets, one-or-two-clip workflow, tools: extract_frames, prelabel, make_dataset, draw_zones, finetune, eval_counts, run_on_clip).


`vision/extract_frames.py` (frames) -> label ~300 in CVAT/Roboflow -> `vision/finetune.py`
(prints BEFORE and AFTER mAP) -> `vision/run_on_clip.py` (counts per zone, posts to the server).
Fill `vision/class_map.json` after printing the model's class names. These scripts need
ultralytics/OpenCV and a GPU; they are **untested here** except the zone counting, camera health
and frame extraction (tests in `tests/test_vision.py` and `tests/test_vision_tools.py`).

## What is real and what is simulated (say this out loud)

| Part | Status |
|---|---|
| Safe controller rules, fallback ladder, priority pre-clear/hold/recover, signing, replay checks, audit | Real code, tested |
| Driver page, GPS slider/phone GPS, dashboard | Real code; phone GPS needs https or localhost on most phones |
| Traffic, queues, ambulance movement | **Toy model, not SUMO.** Do not quote its numbers as results |
| Camera and radar | **Modelled** (assumptions in `sensors.py`) unless the vision feed is running |
| Power cut | Modelled battery; no real battery |
| Board firmware | C core matches the Python spec on random inputs (tested on a PC); sketch not yet run on a real board; LEDs not wired |

Sanity results from the toy world (8 seeds, 12 min): with balanced demand adaptive and a well-tuned
fixed plan are about equal on delay (adaptive has shorter queues); with main-road-heavy demand
adaptive waits about 29 s vs 65 s for fixed; in 1.5x peak demand both are bad and the ambulance trip was the same 128.7 s as with fixed-time
(I did not investigate why). Use the SUMO runs for claims.

## Known limits

- Demo runs on http; login could be sniffed. A real system needs TLS and credentials issued by the control room.
- Control-room buttons are not authenticated in the demo.
- Straight east-west corridor, one lane model, no turns, no pedestrians yet.
- Priority hold is capped by severity (25 / 40 / 60 s) so cross traffic is never starved.
- If tracking stops for 5 s the junctions release priority on their own.

## Vision base model and results

Base detector: COCO YOLO11s from Ultralytics (credit Ultralytics/COCO). The IISc UVH-26 weights were dropped on 20 Dec because the checkpoint was broken (see the vision guide). Our work: the fine-tune, zones, counting, camera-health check and the numbers.

## Simulation results

See [`docs/process/simulation-results.md`](docs/process/simulation-results.md). Final numbers: real Chennai OSM map, 26 signals, traffic set to real rush-hour speed (4%), 10 seeds, perfect sensors:
- FailSafe vs fixed-time: signal waiting -22%, longest queue -33%, in all 10 seeds.
- FailSafe vs SUMO actuated: signal waiting -12%, in all 10 seeds.
- Ambulance (2.5 km, 7 signals): FailSafe + priority halved travel time vs fixed-time, and all 30 ambulances arrived within 30 min (26 of 30 did not under fixed-time). Priority on top of FailSafe adds about 8%, not yet proven.

Demo v2 (Chennai SUMO map, 5 ambulance classes, CM convoy, new dashboard, 115 tests) is described in [`docs/process/demo-v2-build.md`](docs/process/demo-v2-build.md). The v4 judges' dashboard and ride comparison (class 5: 17.6 min on ordinary timers, 8.4 min priority off, 5.9 min priority on, 10 patterns) are in [`docs/process/demo-v4-judges.md`](docs/process/demo-v4-judges.md), and the 3D view is in [`docs/process/demo-3d-view.md`](docs/process/demo-3d-view.md). None of that code is in this repo yet.

The snapshot contract for plugging SUMO into the dashboard is in [`docs/process/contract-sumo-snapshot.md`](docs/process/contract-sumo-snapshot.md).

## What is real and what is simulated (say this out loud)

| Part | Status |
|---|---|
| Safe controller rules, fallback ladder, priority pre-clear/hold/recover, signing, replay checks, audit | Real code, tested |
| Driver page, GPS slider/phone GPS, dashboard | Real code; phone GPS needs https or localhost on most phones |
| Traffic, queues, ambulance movement | **Toy model, not SUMO.** Do not quote its numbers as results |
| Camera and radar | **Modelled** (assumptions in `sensors.py`) unless the vision feed is running |
| Power cut | Modelled battery; no real battery |
| STM32 / LEDs | Not built yet; software safe controller stands in |

Sanity results from the toy world (8 seeds, 12 min): with balanced demand adaptive and a well-tuned
fixed plan are about equal on delay (adaptive has shorter queues); with main-road-heavy demand
adaptive waits about 29 s vs 65 s for fixed; in 1.5x peak demand both are bad and the ambulance trip was the same 128.7 s as with fixed-time
(not investigated; queues too long to clear is the likely cause). Use the SUMO runs for claims.

## Known limits

- Demo runs on http; login could be sniffed. A real system needs TLS and credentials issued by the control room.
- Control-room buttons are not authenticated in the demo.
- Straight east-west corridor, one lane model, no turns, no pedestrians yet.
- Priority hold is capped by severity (25 / 40 / 60 s) so cross traffic is never starved.
- If tracking stops for 5 s the junctions release priority on their own.
