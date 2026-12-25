# FailSafe Signal demo v2: build notes (22 Dec 2026)

> **Repo status:** the v2 code described here (`failsafe/priority.py`, `sumo_sim.py`, the new dashboard, 115 tests) is on Hitesh's laptop and is **not in this repo yet**. The repo holds the v1 demo (82 tests). Later versions are in [demo-v4-judges.md](demo-v4-judges.md) and [demo-3d-view.md](demo-3d-view.md).

Decisions taken with Hitesh on 22 Dec: **Chennai map** (not Srikakulam), **5 ambulance classes + ETA switch-on**, **HTTPS certificate via `pip install cryptography`**, **Leaflet bundled locally**.

## Run
`pip install cryptography` once, then `python run_demo.py --sumo --scale 0.04` (optional `--hospital "NAME"`, only for a hospital checked on the map).
- Control room: http://localhost:8000/ (CTRL-01 / 2468)
- Ambulance phone: https://LAPTOP-IP:8443/ambulance (AMB-101 / 4821)
- CM convoy pilot: https://LAPTOP-IP:8443/convoy (CVY-01 / 5150)
- Old pages: /classic, /driver. Windows hotspot address is usually 192.168.137.1.

## What was built
- `failsafe/priority.py`: classes 1-5 (caps 20/30/40/50/60 s; horizon 1/1/2/whole/whole). T_on = ETA - (T_clear + queue x 2 s + 5 s). Ambulance beats convoy (convoy DEFERRED, not cancelled). Convoy: 35 s cap, tail-cleared release, one cycle between grants. Release on pass, cap, cancel or 5 s lost tracking, then 20 s RECOVERING. ETA error and switch-on-to-green are measured live.
- CM convoy: request, then control-room approval (signed), then start. Its position appears only in the signed control-room view and on the pilot's own page. Public state and ambulance page: "CM convoy active on corridor" + junctions only. Tested.
- Security: roles per login prefix, GPS implausible-jump and off-route rejection, counters and an event table, attack demo buttons (8 kinds).
- New faults: rain, night (simulated camera effect), junction link lost.
- Dashboard: Leaflet map of the SUMO roads (offline), rung colours, priority halos, stopped/moving vehicles, plain-language status line, KPI tiles, corridor junction cards, priority panel, results charts from the 4% batch, event log, junction health, hardware and comms, security. A source badge on every value; a binding test checks every value maps to state.
- Tests: 115 pass on the real Chennai map (22 Dec, Linux; not yet on the Windows laptop).

## Update after running on the real Chennai map (22 Dec, package failsafe-demo-v3.zip)
- Queue count fixed: at J2 the queue is about 230 m, over two road segments; only the last segment was counted.
- Ambulance hold cap now counts seconds of its own green (a hold never exceeds cap + 30 s), and a still-stuck ambulance may ask again after the 20 s recovery. Convoy rules unchanged. Switch back in `failsafe/priority.py`: `REPEAT_HOLD = None`, `CAP_FROM_GREEN = False`. Chosen on seeds 11-16, tested on seeds 1-10.
- Dashboard: map opens on the corridor (button for the whole map), cleaned junction names, "clearly worse" is shown if it happens.

v2 priority batch, 10 seeds, 4% demand, 1 ambulance per run:

| | Fixed-time | FailSafe | FailSafe + priority |
| --- | --- | --- | --- |
| Ambulance travel time | 1289 s | 489 s | 439 s |
| of which waiting to enter the map | 484 s | 23 s | 23 s |
| Not arrived after 23 min | 6 of 10 | 0 | 0 |
| Others' average delay | 315 s | 297 s | 291 s |

- Can claim: ambulance clearly faster with FailSafe than fixed-time (10/10 seeds). In the 4 seeds where all arrived, time on the road was 1034 s vs 494 s.
- Cannot claim: that priority itself makes it faster (-10 %, 7/10 seeds, p = 0.34).
- Always say that travel time includes waiting to enter and that fixed-time is a lower limit.

## Still to do on the laptop
1. Run the v3 package on the Windows laptop.
2. Test phone GPS over https on the hotspot well before demo day.
3. Check a destination hospital. OpenStreetMap has "Laksha Hospital" about 110 m from the corridor end (not verified).
4. Decide on speed limits: 34 of 38 route segments allow 100 km/h (SUMO default where OSM has none). Fixing it means rebuilding the map and repeating every batch.

## Not built / limits
One ambulance at a time. Headway and margin not measured. Priority holds a whole phase. No sublane model or auto-rickshaw type. No Webster or max-pressure baselines. Toy fallback has no convoy. Demo control buttons are not authenticated. Vision fine-tune and STM32 are Avaniko's track.
