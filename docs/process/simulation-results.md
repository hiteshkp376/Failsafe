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

Files used: `run.py` was not saved. It needs to be regenerated and committed to `sim/` before these numbers can be reproduced.

# Real Chennai network, 10 seeds (20-21 Dec 2026)

**Setup.** SUMO 1.29 on an OSM Web Wizard map of Chennai (around lat 13.05, lon 80.24) with its 26 real OSM signals, all other junctions unsignalised. Traffic: 5% of the wizard's demand (cars, motorcycles, buses, trucks), 30 min per run, first 5 min not measured. 10 seeds; in each seed all three modes get the same traffic. Script: `adaptive_tls.py` (kept in D:\Srikakulam on Hitesh's laptop; **not in this repo yet**, add it to `sim/`).
- **Fixed:** fixed-time copy of the map's signal plans.
- **Actuated:** SUMO's vehicle-actuated control as built by the wizard, with jam-threshold 30 s (already has some jam handling, so it is a strong baseline).
- **FailSafe:** actuated timing plus the exit-blocked check (every 2 s; if the front vehicle of every green lane is heading into a road that is over 75% full and slower than 2 m/s, and another approach has at least 1 PCU that can move, the green is ended early; yellow and all-red never cut). It ended about 39 greens per run.

**Network is congested:** about 5 min average waiting per vehicle, about 250 vehicles queued at signals at any time; worst run 4.9% vehicles stuck or not entered (valid, but close to the 5% limit).

| Average of 10 seeds | Fixed | Actuated | FailSafe |
|---|---|---|---|
| Waiting at the 26 signals (veh-h) | 106.9 | 104.8 | 101.7 |
| Max queue at signals (veh) | 419.8 | 369.5 | 355.4 |
| Avg wait, all vehicles (s) | 319.3 | 299.2 | 293.0 |
| Avg delay, all vehicles (s) | 402.0 | 379.8 | 375.2 |
| Trips finished | 3717 | 3878 | 3954 |

**Clear results** (rule: better in at least 9 of 10 seeds, sign test p < 0.05, 95% range not crossing 0):
- FailSafe vs fixed: max queue at signals -15.3% (10/10 seeds), avg wait -8.2%, avg delay -6.7%, trips finished +6.4% (each 9/10).
- Actuated vs fixed: max queue -12.0%, avg delay -5.5%, finished trip time -4.9% (each 9/10).

**Not clear (do not claim):**
- FailSafe vs actuated: nothing reached the rule. Direction favoured FailSafe in most seeds (signal waiting -2.9%, 7/10; stuck vehicles -12.4%, 8/10; trips +2.0%, 8/10). The exit-blocked check is promising but unproven.
- Total waiting at the signals vs fixed: -4.9% for FailSafe, 7/10 seeds only.

**Caveats:** one map and one traffic level; 30 comparisons were tested, so one or two "clear" results could be chance (the 10/10 max-queue result, p = 0.002, is the strongest); perfect detection (no camera or radar noise); SUMO only approximates lane-less traffic; small gains because the network is congested and most junctions have no signal.

**Safe pitch line:** "On a real Chennai network across 10 simulated traffic days, FailSafe cut the longest queue at signals by 15% in every day and finished 6% more trips than fixed-time signals."
