# FailSafe Signal: the smart signal nobody has to switch off

Team TECH BALLERS, Chennai Institute of Technology | AVISHKAAR, Urban Mobility and Traffic Management

## Problem statement
Indian cities are spending thousands of crores on AI traffic signals, but on the days that matter most, they get switched off. When heavy rain hits, the power cuts out or a VIP convoy is coming, traffic police take the junction back and run it by hand. Cyberabad police did exactly that during a downpour in June 2026. Cameras struggle in rain and at night, VIP and ambulance movement is handled by manual override, and each junction costs anywhere from Rs 10 lakh to over Rs 1 crore (our division of reported totals). So the smart signal is only smart when the weather is good and the road is clear.

## Solution abstract
FailSafe Signal is a low-cost adaptive junction controller built for the bad day, not the sunny one. It pairs radar with a camera, so a blinded camera never means a blind junction. If a sensor weakens, the signal steps down gracefully, from adaptive to fixed-time to flashing, and climbs back up on its own when things recover. A battery and solar backup keeps the junction running through a power cut, switching off the AI first and the safety logic last. For ambulances and VIP convoys, an authorised app sends a signed request ahead so the road is cleared before the vehicle arrives, and then control returns to normal automatically. A separate safety controller is the only unit that switches the lights, so conflicting greens can never happen. Target: under Rs 10 lakh per junction (a design goal, not a quote), tested first in the SUMO simulator and then on a scaled four-way model.

One line: other systems make the signal smarter; we make it dependable.

## Top 3 novel features
1. Radar plus camera fusion with a per-lane confidence score and a fallback ladder.
2. Power-cut mode that sheds AI first and safety last.
3. VIP and ambulance priority that clears the road ahead and hands control back on its own.

## Tech stack
**Hardware**
- Radar: TI mmWave (IWR6843 / AWR1843 family), 77 GHz
- Camera: wide-angle 1080p, classifies Indian vehicle types
- Queue-tail sensor: low-cost ToF or ultrasonic at the exit (type still to be decided)
- Edge compute: NVIDIA Jetson Orin Nano Super (~15 W)
- Safe controller: STM32 with hardware watchdog (the only unit that switches lamps)
- Lamp driver: opto-isolated relay or triac board
- Power: 12 V 40 Ah LiFePO4, solar with MPPT controller, INA219 power monitor

**Software**
- Detection: YOLO-family model trained on IISc UVH-26, exported with TensorRT
- Fusion and fallback ladder: Python state machine on the Jetson, mirrored by a hard-coded fallback on the STM32
- Timing optimiser: rule-based adaptive timing first, optional RL later
- STM32 firmware: C (FreeRTOS or bare-metal state machine); Jetson to STM32 over UART or CAN with checksums
- VIP app: FastAPI + React, OpenStreetMap routing, signed (JWT or HMAC) requests, audit log in SQLite or PostgreSQL
- Siren assist: MEMS mic, 500 to 2,000 Hz band filter (assist only, never the sole trigger)
- Health log: MQTT to a Grafana or Streamlit dashboard

**Simulation and testing**
- SUMO with TraCI against a fixed-time baseline under rain, blind-camera, power-cut and convoy scenarios
- Python (pandas, matplotlib) for result charts
- Scaled four-way junction model driven by the real STM32 and Jetson
- Success measures: average delay, maximum queue, time in each fallback state, recovery time after a convoy, zero conflicting greens

## Build order
SUMO baseline and fallback state machine, STM32 safe controller, camera detection, radar fusion (keep a mock feed as backup), VIP app, siren add-on.

## Note
Budget (about Rs 65,000 to 95,000 plus one radar evaluation board) and part prices are estimates and need re-checking.
