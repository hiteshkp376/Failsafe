# FailSafe Signal: simulation results (17 Dec 2026)

Run in SUMO with TraCI on one 4-way junction (2 lanes per approach, 300 m approaches), 1 hour of traffic plus 5 ambulances per run, 5 random seeds. Sensors are idealised (perfect queue counts); radar and camera are not modelled.

**Traffic:** about 2,800 vehicles per run. Mix 40% two-wheelers, 35% cars, 14% autos, 5% buses, 6% trucks. Demand per hour: west 1200, east 1000, north 350, south 300 (heavier east-west).

**Controllers**
- Fixed-time: SUMO default, 42 s green each way plus 3 s yellow.
- Hand-tuned fixed: 60 s east-west, 24 s north-south.
- Adaptive: queue-pressure rule, min green 8 s, max green 50 s, ambulance pre-clear within 120 m.
- Adaptive with outage: sensors fail for minutes 20 to 30 and the controller falls back to the fixed plan, then recovers.

| Scenario | Avg delay per vehicle | Longest queue (stopped vehicles) | Avg ambulance crossing |
|---|---|---|---|
| Fixed-time (default) | 88.4 s | 113.8 | 105.0 s |
| Hand-tuned fixed | 97.1 s | 116.0 | 105.4 s |
| FailSafe adaptive | 16.6 s | 33.4 | 63.3 s |
| Adaptive, 10-min sensor outage | 23.8 s | 62.2 | 62.9 s |

Adaptive beat the default fixed plan in all 5 seeds (delay 14.9 to 19.1 s vs 57.7 to 124.8 s).

**Caveats:** one junction only; perfect sensors; SUMO's sublane model only approximates lane-less traffic; the ambulance gain also reflects lower general congestion; the demand mix was chosen by us. Re-run with real sensor noise before claiming field gains.

Files used: `sim/run.py` was not saved. It needs to be regenerated and committed to `sim/` before these numbers can be reproduced.
