# Snapshot contract v2: what GET /api/state returns (toy world and SUMO)

Updated 21 Dec 2026 after reading `sim.py`, `app.py`, `contracts.py`, `web/index.html`, `web/driver.html`, `common.js`. Code: `snapshot_contract.py` (validator + examples).

## Decision
- **v1 stays exactly as it is.** v1 = what `Simulation.snapshot()` + `App.state()` return today. The current dashboard and driver page read only v1 fields, so they keep working in toy mode and SUMO mode.
- **v2 only adds fields** (`v`, `source`, `map`, `vehicles`, `vehicles_total`, per junction `name`, `lon`, `lat`, `approaches[]`, `src`, ambulance `lon`, `lat`, `route`). New dashboard parts read those.
- **Transport stays as is:** pages poll `GET /api/state` every 300-400 ms. No WebSocket needed for the demo.
- **SUMO plugs in behind the same object.** A SUMO simulation class with the same methods as `Simulation` (`step`, `snapshot`, `reset`, `set_fault`, `start_trip`, ...) lets `app.py` and the security code stay almost unchanged.

## How SUMO fills the old v1 fields
- Each incoming road goes into the nearest compass slot (N/E/S/W) by the direction it comes from. An empty slot gets lamp `X` and queue 0. Two roads in one slot: queues add, lamp shows the most open (G > Y > R). Approximate, only for the old cards; exact per-road data is in `approaches[]`.
- `x` = metres along the ambulance route (junctions off the route: `null`), so the straight corridor drawing still works.
- `phase` = `EW`/`NS` when the green roads fit one pair, else `P<n>` (SUMO phase index).

## Junction lists
- `junctions` = signals on the ambulance corridor, in route order, named J1, J2, ... (`x` = metres along the route). This is what the old dashboard draws.
- `junctions_all` (v2) = every signal on the map, same shape.
- `priority_state` uses controller.py's words: none, armed, preclearing, holding, recovering, capped. `state`: GREEN, YELLOW, ALLRED, FLASH.

## Step 2 built (21 Dec): `sumo_sim.py`
SumoSimulation has the same methods as `Simulation` (reset, step, run, snapshot, set_fault, clear_faults, set_override, inject_vision, start_trip, cancel_trip, gps_update) and a `world` with t_ms, demand, amb.
- Rung A: SUMO actuated + exit-blocked check. B: actuated only. C: fixed_ref. D (processor crash): lamps blinking, 2 s all-red on restart. Fixed mode = rung C, no priority.
- Priority: pre-clear within 150 m, hold, caps 25/40/60 s, release on pass/cap/lost GPS, 20 s recovering label.
- Power cut: same battery model as the toy world (camera off below 70 %, radar below 35 %).
- Limits: no sensor noise yet; vision counts are displayed but do not drive the SUMO controller; real phone GPS is not map-matched to Chennai roads (slider works).
- Tested on a stand-in 4x4 grid at Anna flyover coordinates (not Chennai streets): 5/5 tests (override gives both E and W green, priority on vs off same seed 192 s vs 199 s, fixed mode, GPS trip + lost tracking release, bad inputs/demand/reset); 720-snapshot scripted recording, 0 invalid, all rungs A-D and priority states seen.
- Changed files (not yet copied into the repo): app.py (optional `sim` argument; GPS clamp uses the route ends), index.html and driver.html (lamp `X`; corridor and slider ends read from the state; toy view unchanged if world START_X = -250 and END_X = 1050, to confirm).

## Wired into the demo (21 Dec, failsafe-demo-sumo.zip)
- `python run_demo.py --sumo [PATH] [--scale 0.05] [--sumo-gui]`; falls back to the toy corridor with an event-log line if SUMO cannot start. `--serial` is toy-only.
- SUMO modules live in `failsafe/` (sumo_sim, snapshot_contract, adaptive_tls, priority_test). `id` = J1..Jn on the route, `tls` = SUMO id.
- Dashboard: fault list built from the state; footer, metrics line and map caption say SUMO when in SUMO mode; toy view unchanged (START_X -250, END_X 1050 confirmed in world.py).
- Tests: 91 passed with SUMO (82 existing + 9 new), 82 passed + 9 skipped without SUMO. Real HTTP run checked: signed trip via J1-J5, unsigned/forged rejected, reset to fixed, fallback. Screenshots checked in Chrome.

## Open items
1. **Not yet run on the real Chennai map** (waits for the priority run to finish; both use the same scenario folder).
2. Step 3: new map view on the dashboard from the v2 fields (real geometry, all signals, vehicles).
3. **Severity** stays 1-3 (driver app, `PriorityUpdate`, first SUMO priority run). The 5-class table from the master prompt is a later change to all of them together.
4. **Junction names** come from SUMO ids until the Chennai vs Srikakulam choice is made.
5. **Override buttons** send `EW`/`NS`; on irregular SUMO junctions they need a different meaning (later).

## Tested
- Both examples (toy v1, SUMO v2) pass `validate()`.
- Every field `index.html` and `driver.html` read from the state is in the v1 lists (checked by scanning the pages).
- 13 broken cases are rejected (a v1 field removed, lamps missing a side, bad lamp colour, mode renamed, SUMO junction without lon, no map bounds, bad slot, confidence above 1, negative count, bad vehicle kind, severity 5, wrong version, bad event kind).
- A toy snapshot without v2 fields is still valid.
