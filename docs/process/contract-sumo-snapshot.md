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

## Open items
1. **Lamp `X` (no road on that side)** needs one line in `index.html` and `driver.html`: add `X` to `COL` (e.g. transparent). Otherwise the old pages draw a black dot.
2. **`priority_state` values.** The dashboard checks `holding` and `preclearing`; the full list is in `controller.py` (not seen yet). SUMO priority must use the same words.
3. **Severity** stays 1-3 (driver app, `PriorityUpdate`, first SUMO priority run). The 5-class table from the master prompt is a later change to all of them together.
4. **Junction names** come from SUMO ids until the Chennai vs Srikakulam choice is made.
5. **Override buttons** send `EW`/`NS`; on irregular SUMO junctions they need a different meaning (later).

## Tested
- Both examples (toy v1, SUMO v2) pass `validate()`.
- Every field `index.html` and `driver.html` read from the state is in the v1 lists (checked by scanning the pages).
- 13 broken cases are rejected (a v1 field removed, lamps missing a side, bad lamp colour, mode renamed, SUMO junction without lon, no map bounds, bad slot, confidence above 1, negative count, bad vehicle kind, severity 5, wrong version, bad event kind).
- A toy snapshot without v2 fields is still valid.
