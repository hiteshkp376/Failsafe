# FailSafe Signal: full scope in 4 days (revised 17 Dec 2026, 09:30)

Nothing from the 14-day plan is removed. It is compressed by running tracks in parallel and by starting the slow things (labelling, fine-tune, firmware, board orders) on Day 1. Written for 4 people at about 14 working hours a day. That is heavy, and the chart (schedule_full.png) shows where it is tightest.
The final-round date is not in the project notes. If you have more than 4 days, the same plan just gets slack.

## 1. Scope (everything stays)
- SUMO 3-junction corridor, mixed traffic, fixed-time baseline, max-pressure baseline
- Queue estimate, fusion with per-approach confidence, fallback ladder A/B/C/D
- Limit-line rule, exit-blocked check, pedestrian phase
- Failure buttons: camera blind, radar weak, both weak, power cut, controller fault
- VIP/ambulance priority: driver app with emergency type and severity, route + arrival times, pre-clear, recover
- Website: control room dashboard + driver page; signed requests, expiry, replay protection, audit log, unsigned requests rejected live
- Own fine-tuned vehicle detector with before/after numbers and a per-class table; night/rain check; zone counts into junction 1
- STM32 safe controller with watchdog, LEDs, hardware-in-the-loop, fault-injection tests
- Cost table (estimates), video, slides, Q&A

## 2. The one thing that depends on delivery: the radar
- I checked listings on 17 Dec 2026. The TI IWR1843BOOST is sold through Mouser India (the page warns of import fees and customs delays), and listings show manufacturer lead times of 12 to 18 weeks. A board arriving inside 4 days is not realistic.
- So the radar track is built twice: the simulated radar (radar readings made from SUMO with noise and dropouts) is the plan, and a real-radar test is added only if you already have a board or your college lab does. The hatched bar in the chart is that conditional work.
- Pitch wording: "radar is simulated in this prototype; the TI traffic-monitoring firmware provides tracking, and real-road tests are the next phase."

## 3. Which STM32
**Buy: NUCLEO-F446RE** (STM32 Nucleo-64, STM32F446RE).
- One USB cable does flashing, debugging and a virtual COM port to the laptop (that is your controller-to-safe-controller UART, with no extra adapter).
- 12 LED outputs (4 approaches x red/yellow/green) fit easily; it has an independent watchdog (IWDG) and plenty of timers for the clearance and min-green logic.
- Lots of tutorials and CubeMX examples, which matters on a 4-day clock.
- Equivalent cheaper boards that also work: NUCLEO-F401RE or F411RE (about the same pin count), or NUCLEO-F103RB / G071RB if you find one cheaper. You need no more than Cortex-M0/M3 power for this job.
- Prices I saw: about ₹1,585 (a Bengaluru reseller, ships in 7 to 10 days), ₹3,200 (Amazon.in listing), ₹3,753 (Ubuy, imported). F401RE/F411RE were listed near ₹2,241 on a price tracker from Nov 2025. Prices and stock change, so check today.
- Delivery inside 4 days is not verified. Ask your college ECE lab / IDEA Lab first, and call local Chennai electronics shops before going. Order one spare if budget allows.
- Also buy: 12 LEDs (red, yellow, green x 4), 12 x 330 ohm resistors, a breadboard, jumper wires. The Nucleo's USB cable powers all of it.
- Check the user manual for which USART is wired to the ST-LINK virtual COM port on your board (on Nucleo-64 boards it is normally USART2; from memory).

## 4. Roles
- P1 simulation, controller, scenario runs and metrics
- P2 vision: footage, labels, fine-tune, zone counts, night/rain check
- P3 server, website, driver app, signing
- P4 STM32 firmware, LEDs, hardware-in-the-loop, fault injection, then cost table, video, slides, Q&A
P4 carries the most. If the team is 4, P3 takes the slides on Day 4. If you have 3 people, drop the radar track and merge P3 and P4's web work.

## 5. Hour 0 (all): contracts
- Vision to controller: {junction, approach, time, count, occupancy, confidence}
- Controller to server (1 s): {junction, phase, queues, rung, power_mode, sensor_health}
- Server to controller: {request_id, route, eta_per_junction, severity, expiry, signature}
- Controller to safe controller (UART): {phase, min_green_ms, proposed_green_ms, heartbeat_seq}; no heartbeat for 2 s means flashing
- Shared repo, same Python version, SUMO on every laptop, UVH-26 weights downloaded (Hugging Face iisc-aim/UVH-26)

## 6. Day by day (see schedule_full.png)
**Day 1 (Gate 1 at the end)**
- P1: SUMO corridor, mixed traffic, fixed baseline via TraCI; start queue estimate and max-pressure.
- P2: record a clip at a Chennai junction (include dusk if you can); extract frames; run the pretrained UVH-26 model; start pre-labelling.
- P3: FastAPI server, WebSocket, contracts, map with fake data; start dashboard.
- P4: STM32 firmware: state machine (min green, all-red, conflict table), IWDG, UART parser, LEDs blinking.
- Gate 1: baseline runs, firmware blinks LEDs, clip and frames ready.

**Day 2 (Gate 2 at the end)**
- P1: fusion + confidence, fallback ladder; adaptive vs baseline numbers by evening.
- P2: finish corrections; start the fine-tune early (free Colab GPU if available) and keep it running overnight; before/after evaluation.
- P3: dashboard live from the controller; driver app, routing, arrival times, severity.
- P4: controller drives the LEDs through the safe controller (hardware-in-the-loop); radar test only if a board exists.
- Gate 2: ladder and adaptive numbers, fine-tune done, dashboard live.

**Day 3**
- P1: failure buttons, VIP pre-clear and recover, limit-line, exit-blocked, pedestrian phase.
- P2: zone counts into junction 1; night/rain evaluation; per-class table.
- P3: signing, expiry, replay protection, misuse tests, audit log, unsigned-request rejection.
- P4: fault injection (cut heartbeat, conflicting phases, too-short green); cost table.
- Seeded scenario runs begin late Day 3.

**Day 4**
- First 2 hours: finish scenario runs, integrate. Freeze: bug-fixes only.
- Backup video of the full demo; slides with real numbers; Q&A sheet.
- Three timed rehearsals, fully offline. Pack laptops, chargers, the Nucleo, LEDs, a spare cable, a pen drive with SUMO, code, weights and the video.

## 7. Where it will break (watch these)
- **Fine-tune:** if it is not started by mid-Day 2 you will not have before/after numbers. Report honest numbers even if the gain is small.
- **Integration:** the hour-0 contracts are the protection. Each block must run against fake messages from Day 1.
- **P4 overload:** hardware plus pitch is a lot for one person; share the slides.
- **No sleep plan:** 14-hour days for 4 days hurts rehearsal quality. Protect the three rehearsals on Day 4.
- **If behind, cut in this order:** radar test (already conditional), pedestrian phase, night/rain check, LEDs. Never cut: the baseline comparison, the fine-tune numbers, the ladder, scenario results.

## 8. Say honestly in the pitch
- Radar and power cut are simulated in this prototype; the vision model runs on a recorded clip of our own footage, fine-tuned from IISc's open UVH-26 models.
- Cost under ₹10 lakh per junction is a design goal, not a quote.
