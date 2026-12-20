# FailSafe Signal: build roadmap and how everything talks (14 days)

> **Superseded on 17 Dec 2026 by four-day-plan.md (the team has 4 days). The model table and message contracts below still apply.**

Written 14 Dec 2026. Days are relative to your start. Numbers are examples to tune, prices and ranges are estimates.

## 0. What you are building, in one line
A signal controller that reads two sensor types, decides each second with a safe fallback ladder, and sends only *proposals* to a separate safe controller that alone drives the lamps. A server links it to a control room website and an ambulance/VIP driver app.

## 1. Pretrained models: what exists, what to build yourself
(Checked by reading the pages on 14 Dec 2026. I have NOT run any of these weights. Test each on your own frames first.)

| Block | What exists | Notes | Verdict |
|---|---|---|---|
| Vehicle detection | IISc **UVH-26** weights on Hugging Face (iisc-aim/UVH-26): YOLOv11 S/X, RT-DETRv2 S/X, DAMO-YOLO. Repo is Apache-2.0; the Ultralytics YOLO code underneath is AGPL-3.0. | Page says 14 classes but its table lists 13: hatchback, sedan, SUV, MUV, bus, truck, three-wheeler, two-wheeler, LCV, mini-bus, tempo-traveller, bicycle, van. Only the majority-voting label variants are released. | **Start here, then fine-tune.** |
| Vehicle detection (CCTV view) | **BMD-45**: 45,986 images (1920x1080), 481,947 boxes, 14 classes, from 3,679 Bengaluru Safe City pole-mounted CCTV cameras. Weights for YOLOv12-S/X, RT-DETRv2, RF-DETR, D-FINE. CC BY 4.0. | **Daytime only (06:00-18:00).** Matches the "reuse existing signal cameras" story. | **Good second option.** |
| Night / rain | Nothing I found covers it. | BMD-45 is daytime only, so your own night and rain frames are a real contribution. | **Build: this is your own work.** |
| Radar detection + tracking | TI **traffic monitoring lab** for IWR6843ISK / IWR1843BOOST: on-chip detection, clustering and GTRACK tracking across lanes. | Default config has static clutter removal ON, so the point cloud shows moving objects only. The page doesn't say what happens to a vehicle that stops, and gives no maximum range. Quickstart needs mmWave SDK 3.5, MATLAB Runtime 2019a, Windows. | **Use as is, then test stopped vehicles.** |
| Signal control | **RESCO** (SUMO benchmark): baselines fixed-time, greedy, max-pressure; RL agents IDQN, IPPO, MPLight, FMA2C. | The page does not say pretrained models are provided. | **No trusted pretrained model. Use max-pressure (no training), RL only as a stretch.** |
| Fusion, fallback ladder, queue estimate, limit-line rule, VIP pre-clear | None found. | This is your original work. | **Build.** |
| Routing + ETA | OpenStreetMap + networkx. | No ML needed. | **Library.** |
| Siren detection | Removed from the design. | | n/a |

Why this matters: last time a downloaded model cost you the IEEE Edge AI event. Here the pretrained detector is only the start. Your own parts are the Chennai fine-tuning (including night and rain), the fusion and ladder, the queue estimate and the priority logic, with before/after numbers for each.

## 2. System parts and the messages between them
1. **Camera -> vision service** (10 fps): detector output, then zone counts per approach.
2. **Radar -> radar service**: tracks {id, range, speed, age}; adapter for the TI output.
3. **Fusion**: per approach {queue_est, arrivals, departures, conf_cam, conf_radar, health}.
4. **Controller** (state machine A/B/C/D + max-pressure + rules): once a second sends the safe controller {phase, min_green_ms, proposed_green_ms, heartbeat_seq} over UART.
5. **STM32 safe controller**: accepts or refuses; replies {lamp_state, fault, mode}. No heartbeat for 2 s = flashing.
6. **Controller <-> server** (WebSocket): up {junction, phase, queues, rung, power_mode, sensor_health}; down {request_id, route, eta_per_junction, severity, expiry, signature}.
7. **Driver app -> server**: {vehicle_id, lat, lon, speed, emergency_type, severity}; server computes ETAs and sends signed requests only to junctions within the next minute or so.
8. **Control room website <-> server**: live map, alerts, logs, manual override.
9. **Power manager -> controller**: mode A/B/C (demo: a software switch).
10. **Health log**: every rung change, request and refusal, with a timestamp.

See control_loop.png for the per-tick decision flow and architecture.png for the block view (not in the repo yet).

## 3. How to build the interactive signal
**Layer 1: simulation twin (days 1-8).** SUMO + TraCI, a 3-junction corridor with mixed traffic.
- Each step: read vehicle positions or lane detectors, apply a sensor noise/dropout model to make "camera" and "radar" readings, compute fusion, run the controller, set the phase through TraCI.
- Scenario script injects failures: camera blind, radar weak, both weak, power cut (mode C), controller fault, VIP convoy, ambulance request.
- Baselines to beat: fixed-time and plain max-pressure.

**Layer 2: safe controller (days 1-5, tested days 8-11).** STM32 or Arduino with 3 LEDs per approach. State machine: min green, all-red clearance, conflict table, heartbeat watchdog -> flashing. Controller talks to it over serial. Fault-injection tests: cut heartbeat, send conflicting phases, send too-short green. Log the results.

**Layer 3: web (days 1-9).** FastAPI + WebSocket + SQLite; Leaflet map; one website with a control room view and a driver view. Signed requests (HMAC or Ed25519) with expiry and replay protection; reject unsigned requests live in the demo.

**Layer 4: real inputs (days 1-11).** Own footage -> fine-tuned detector -> zone counts into junction 1. One real radar lane if the outdoor test works. Everything else stays simulated and is labelled as simulated.

**Repo layout (original plan)**
```
failsafe/
  sim/            SUMO network, routes, scenarios, noise models
  vision/         detector wrapper, zones, evaluation
  radar/          reader/adapter, simulated radar model
  fusion/         confidence, queue estimate
  controller/     ladder, max_pressure, limit_line, vip, power
  safe_controller/  STM32 C code, state machine, watchdog
  server/         FastAPI, signing, routing, logs
  web/            dashboard + driver page
  tests/          fault injection, scenario runs, metrics
```
(The code that exists today is laid out differently; see the README.)

## 4. Day-by-day (see roadmap.png)
- **Day 0-1 (all):** repo, message contracts, installs, download UVH-26 and BMD-45 weights, choose the clip.
- **Days 1-4:** P1 SUMO network + baseline + queue estimate. P2 footage + first labels. P3 server and contracts. P4 STM32 safe controller + LEDs. *Gate 1 (day 4): baseline and adaptive run end to end.*
- **Days 4-8:** P1 fusion + ladder. P2 labelling + fine-tune. P3 dashboard + driver app + routing. P4 radar outdoor test. *Gate 2 (day 8): all blocks talk through the contracts.*
- **Days 8-11:** P1 limit-line, exit gate, pedestrian phase, scenarios. P2 zone counts into controller, night/rain evaluation. P3 signing and misuse tests. P4 hardware-in-the-loop, cost table. *Gate 3 (day 11): results in hand.*
- **Days 11-14:** freeze on day 12; backup video; slides; Q&A; three timed rehearsals offline.

## 5. If you are short on time, cut in this order
1. Real radar lane (keep it simulated, say so)
2. LEDs and STM32 hardware (keep the state machine in software, say so)
3. Pedestrian phase
4. Exit-blocked check (simulated detector anyway)
Never cut: the baseline comparison, your own fine-tuned model with numbers, the fallback ladder, the scenario results.

## 6. What to verify yourselves
- Run each pretrained model on 50-100 of your own frames before relying on it.
- Check licences (AGPL-3.0 on the YOLO code) before publishing code.
- Test stopped-vehicle behaviour on the TI radar config before claiming queue detection.
- Prices and power numbers are still estimates.
