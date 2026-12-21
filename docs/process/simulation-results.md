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

# Ambulance priority on the Chennai network, 10 seeds (21 Dec 2026)

**Setup.** Same map and traffic (5%, 30 min, 10 seeds). One fixed ambulance route: 2,524 m through 7 signals. 3 ambulances per run (severity 1, 2, 3; departing at 400, 750 and 1,100 s). Modes: fixed, FailSafe without priority, FailSafe + priority (pre-clear within 150 m, hold, caps 25/40/60 s, release after 5 s lost). Script: `priority_test.py`.

| Average of 10 seeds | Fixed | FailSafe | FailSafe + priority |
|---|---|---|---|
| Ambulance travel time (s) | 861.7* | 605.7 | 609.5 |
| Ambulance stopped time (s) | 661.8 | 302.6 | 297.6 |
| Ambulances not finished (of 3) | 2.7 | 0.8 | 0.6 |
| Others avg delay (s) | 408.5 | 372.7 | 378.8 |
| Priority activations / holds hitting the cap | - | - | 19.4 / 5.7 |

*Bug: in fixed, seed 10, no ambulance even entered the network and the script averaged an empty list as 0 s. Without that seed, fixed = 957.4 s.

**Result: priority added nothing measurable on this network.** Priority vs FailSafe: ambulance travel time 5/10 seeds better, +0.6%; others' delay +1.6%, not clear either way. Seed-to-seed swings were ±160 s, far larger than any priority effect.

**What did help the ambulance: FailSafe itself, vs fixed.** Better in 8 of 9 valid seeds, and fewer ambulances stuck (0.8 vs 2.7 of 3 unfinished). Ambulance times are partly biased because unfinished trips count only their time so far, so treat the size of the gain as rough.

**Likely reasons (not yet tested):**
1. The ambulance is stuck in congestion between signals (about 280 vehicles teleported per run, 30% of holds hit the cap), so a green does not move the queue ahead.
2. 150 m pre-clear is too late when queues are longer than 150 m. The design (master prompt 5.6) activates by ETA minus queue discharge time; this test did not.
3. SUMO vehicles do not pull over for the ambulance (the bluelight device was not used).

**Do not claim** that signal priority made the ambulance faster in SUMO. **Can say:** "On the Chennai network, with adaptive FailSafe signals, 3 times fewer ambulances were still stuck after 30 minutes than with fixed-time signals (0.8 vs 2.7 of 3 per run)."

**Fixed 21 Dec:** `priority_test.py` now counts all 3 ambulances in every mode (travel from planned departure to arrival, or to the end of the run; never-entered ambulances count the whole wait). `python priority_test.py --rescore` recomputes the saved runs without rerunning.

## Traffic level check (21 Dec, today's fixed-time signals, 2 seeds per level)

| Level | Avg speed of all vehicles | Busiest signal | Stuck |
|---|---|---|---|
| 1% | 39.2 km/h | 884 veh/h | 0.0% |
| 2% | 29.8 km/h | 1,190 veh/h | 0.5% |
| 3% | 22.1 km/h | 1,529 veh/h | 1.4% |
| 4% | 16.3 km/h | 1,774 veh/h | 2.9% |
| 5% | 12.7 km/h | 1,746 veh/h | 4.2% |

Real Chennai rush hour: 14.6 km/h (evening) to 17.7 km/h (morning), TomTom 2025.
- **5% (used for every result above) is heavier than a real evening peak** (12.7 vs 14.6 km/h).
- **4% matches a real rush hour by speed** (16.3 km/h). Chosen as the main level, although 2.9% of vehicles get stuck (the script's own 1% rule pointed to 2%, which is off-peak speed). Stuck share is disclosed with every result.
- Volumes at the busiest simulated signals (about 1,800 veh/h) are far below the busiest real junctions (about 9,000-10,000 veh/h, which include flyover traffic): the SUMO map congests at lower volumes than real Chennai (no lane-less filtering, wizard junction rules). Match is by speed, not by volume.

## Corrected priority numbers at 5% (rescore of the 30 saved runs)
| | Fixed | FailSafe | + priority |
|---|---|---|---|
| Ambulance travel time | 1,038 s | 708 s | 680 s |
| Ambulance stopped time | 887 s | 420 s | 390 s |
| Not finished (of 3) | 2.7 | 0.8 | 0.6 |
Priority vs FailSafe: -4.0% travel time, 7/10 seeds, p = 0.34: not clear. Priority vs fixed: -34.5% travel time, 10/10, p = 0.002 (mostly FailSafe's own effect). Others' delay +1.6%, not clear.

## Where the ambulance loses time, 3% traffic, 3 seeds (diagnostic, not proof)
Seconds per ambulance, 9 ambulances per mode, all finished:
| | FailSafe | + priority |
|---|---|---|
| moving | 214 | 215 |
| stopped at a RED signal | 124 | 63 |
| stopped at a GREEN signal (road beyond blocked) | 27 | 33 |
| jam away from signals | 11 | 9 |
| waiting to enter the road | 33 | 25 |
| total | 409 | 345 |
- At lighter, closer-to-real traffic, the main loss is red lights, and priority halves it (124 -> 63 s). Jams between signals are small (about 10 s).
- 150 m switch-on is late only sometimes: ambulance already stopped in 9 of 63 switch-ons (14%).
- Every cap (13 of 13) was hit while the ambulance's own light was green: the queue or road beyond, not the light, held it.
- At 5% the network was over-saturated, which buried this effect.

# FINAL: realistic rush hour (4%), 10 seeds each (21-22 Dec 2026)

Traffic level matched to real Chennai rush-hour speed (16.3 km/h under fixed-time). Worst run 3.8% stuck or not entered.

## Signals: FailSafe vs fixed-time vs SUMO actuated
| Average of 10 seeds | Fixed | Actuated | FailSafe |
|---|---|---|---|
| Waiting at the 26 signals (veh-h) | 83.4 | 73.9 | 65.1 |
| Average queue at signals (veh) | 200.1 | 177.3 | 156.3 |
| Longest queue at signals (veh) | 391.4 | 289.1 | 263.1 |
| Avg wait, all vehicles (s) | 253.0 | 244.9 | 232.3 |
| Avg delay, all vehicles (s) | 335.1 | 323.9 | 311.5 |
| Trips finished | 3,610 | 3,662 | 3,761 |

Clear (10 of 10 seeds, p = 0.002):
- FailSafe vs fixed: signal waiting -21.9%, average queue -21.9%, longest queue -32.8%, avg wait -8.2%, avg delay -7.0%, trips finished +4.2%.
- **FailSafe vs actuated: signal waiting -11.8%, average queue -11.8%.** The exit-blocked check (about 24 greens ended per run) now adds a proven gain over a strong baseline. At 5% (over-saturated) it did not.
Not clear: FailSafe vs actuated on longest queue (-9.0%, 7/10), avg wait (-5.2%, 8/10), avg delay (-3.8%, 8/10); trip time of finished trips.

## Ambulance priority
| Average of 10 seeds (3 ambulances each) | Fixed | FailSafe | FailSafe + priority |
|---|---|---|---|
| Ambulance travel time, 2,524 m, 7 signals | 1,016 s* | 555 s | 511 s |
| Ambulance stopped time | 844 s | 284 s | 245 s |
| Ambulances not arriving within 30 min (of 30) | 26 | 3 | 0 |
| Others avg delay | 328 s | 308 s | 313 s |
*lower limit: unfinished trips count only until the end of the run.

- Priority + FailSafe vs fixed: ambulance travel time -49.7%, stopped time -71%, 10/10 seeds (p = 0.002); others' delay also -4.8% (9/10).
- **Priority vs FailSafe alone: -7.9% travel time, 6/10 seeds; stopped time -13.8%, 7/10: not proven.** Others' cost +1.4%, not clear. 0 vs 3 unfinished of 30 is not significant (about p = 0.24).
- Watch item: teleports (stuck vehicles) 138 fixed / 148 FailSafe / 157 priority; priority higher than fixed in 9/10 seeds, but the 95% range crosses 0.

## Safe pitch lines
1. "On a real Chennai map with traffic set to real rush-hour speed, FailSafe cut time spent waiting at signals by 22% and the longest queue by a third compared with fixed-time signals, on every one of 10 simulated rush hours."
2. "It also beat SUMO's own vehicle-actuated signals by 12% on signal waiting, every time."
3. "With FailSafe and ambulance priority, ambulances crossed 7 signals in half the time of fixed-time signals, and all 30 arrived within 30 minutes (26 of 30 did not under fixed-time)." If asked: most of that comes from the adaptive signals; priority adds about 8% on top, not yet statistically proven.
Caveats to say: perfect sensors (no camera/radar noise), one map, SUMO congests at lower volumes than real Chennai, worst run 3.8% stuck.

**Scripts (in D:\Srikakulam on Hitesh's laptop, not in this repo yet):** `adaptive_tls.py`, `priority_test.py`, `check_traffic_level.py` (runs fixed-time at 1-5% demand and compares speed with TomTom 2025 Chennai rush hour and volumes with Kathipara / Panagal Park), `ambulance_trace.py --scale X` (splits each ambulance's time into moving / red / green-but-blocked / jam / waiting to enter).
