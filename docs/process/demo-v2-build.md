# FailSafe Signal demo v2: build notes (22 Dec 2026)

Decisions taken with Hitesh on 22 Dec: **Chennai map** (not Srikakulam), **5 ambulance classes + ETA switch-on**, **HTTPS certificate via `pip install cryptography`**, **Leaflet bundled locally**.

> **Repo status:** the v2 code described here (`failsafe/priority.py`, `sumo_sim.py`, the new dashboard, 111 tests) is on Hitesh's laptop and is **not in this repo yet**. The repo holds the v1 demo (82 tests).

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
- Tests: 111 pass with SUMO (test grid); 98 + 13 skipped without. Two v1 SUMO tests were updated to the v2 internals (same checks).

## Still to do on the laptop
1. Run the demo on Chennai and send a screenshot (only tested on the made-up test grid so far).
2. `python scripts\priority_batch_v2.py --scale 0.04 --seeds 10` (v2 priority numbers; the dashboard shows v1 priority results until then). Then `scripts\export_results.py ... --priority-v2 <csv>`.
3. Test phone GPS over https on the hotspot well before demo day.

## Not built / limits
One ambulance at a time. Headway and margin not measured. Priority holds a whole phase. No sublane model or auto-rickshaw type. No Webster or max-pressure baselines. Toy fallback has no convoy. Demo control buttons are not authenticated. Vision fine-tune and STM32 are Avaniko's track.
