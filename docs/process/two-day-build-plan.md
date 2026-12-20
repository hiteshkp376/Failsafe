# FailSafe Signal: 2-day build plan (TECH BALLERS)

## Scope lock
- Must: SUMO 3-junction corridor with fixed-time baseline; controller (adaptive, queue estimate, limit-line rule, fallback ladder, VIP pre-clear and recover); our fine-tuned vehicle detector with before/after numbers; zone counts from a recorded clip feeding one approach; one website (control room dashboard + priority page) with signed requests; failure buttons; measured results; backup video.
- Nice to have: Arduino/STM32 + LEDs with watchdog; one real radar lane.
- Removed (28 Nov): microphone and siren detection. Ambulance and VIP priority now comes only from the driver app request, plus a manual override on the control room website.
- Dropped for the demo: solar/battery hardware (software power modes instead), Jetson (laptop instead), ML route forecasting.

## Roles
- P1 simulation + controller (SUMO, TraCI, all decision logic)
- P2 vision (frames, labelling, fine-tune, zone counts)
- P3 server + website + driver app (FastAPI, WebSocket, Leaflet map, routing, signing; driver app = phone web app or PWA with GPS, emergency type, severity)
- P4 hardware + radar + pitch (LEDs, watchdog, radar lane, results, slides, video)

## Interfaces (agree in hour 0)
- Vision to controller: {junction, approach, time, count, occupancy, confidence}
- Controller to server, every second: {junction, phase, green_left, queues, state, power_mode, sensor_health}
- Server to controller: {request_id, route, eta_per_junction, expiry, signature}
- Controller to safe controller (serial): lamp states + heartbeat; no heartbeat for 2 s means flashing

## Day 1
- Hour 0-1 (all): lock scope, agree interfaces, shared repo, install SUMO and Python, download pretrained models, pick the clip.
- Hour 1-5: P1 corridor network, mixed traffic, fixed baseline, TraCI loop. P2 extract frames, run pretrained model, label 200-300 frames. P3 server + WebSocket + map with fake data. P4 LEDs + serial + watchdog; radar readout if available.
- Hour 5-10: P1 adaptive logic, queue estimate, limit-line rule. P2 fine-tune on Colab, before/after accuracy, zone counts. P3 dashboard live from controller, priority page. P4 controller drives LEDs; slide skeleton.
- Checkpoint: adaptive vs baseline runs; dashboard live; model fine-tuned.

## Day 2
- Hour 0-4: P1 fallback ladder, failure buttons, VIP pre-clear and recover. P2 vision counts into junction 1, camera-blind detection. P3 route + ETA, signing, reject unsigned. P4 hardware follows all modes.
- Hour 4-7 (all): integrate; run scenarios; record delay, queue, fallback time, ambulance travel time with and without priority.
- Hour 7-10 (all): code freeze; backup video; slides with numbers; Q&A sheet; two timed rehearsals; pack.

## Deployment
- Demo: one or two laptops on the lab LAN; phone opens the website.
- Real: edge box at the junction (Jetson + STM32 safe controller) linked by 4G or fibre to a city server and the website.
