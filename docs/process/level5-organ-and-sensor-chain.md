# Level 5 organ path, sensor chain and convoy sums (25 Dec 2026)

> **Repo status:** the v5 demo code (`failsafe-demo-v5.zip`) is on Hitesh's laptop and is **not in this repo yet**.

## Level 5 in the main demo (`failsafe-demo-v5.zip`, run as before: `python run_demo.py --sumo --scale 0.04`)
The demo is v4 with only these rules added: same dashboard, map, buttons and phone page. Levels 1 to 4, the convoy and the comparison ride gave exactly the same results as v4 in side-by-side runs with the same traffic.

1. When level 5 is chosen (phone page, or the "Level 5" button under "Send an ambulance"), the pickup and drop choices appear. They are hidden for levels 1 to 4.
2. The control room accepts or refuses (CTRL-01). Nothing changes on any signal before that.
3. Every signal between pickup and drop turns green through the normal yellow and all-red. The ambulance leaves when all are green.
4. Each junction goes back to normal as soon as the ambulance has crossed it.

Rules: no 60 s hold cap on an accepted path. Released if GPS is lost for 5 s, if cancelled, or after 15 min at one junction. A junction with a crashed computer cannot join. A CM convoy waits. A level 5 request without a plan is refused. The three comparison buttons and their recorded results did not change. On the toy practice road there is approval but no full green path.

**Tested on a made-up test map (9 signals, 2.6 km), not on the Chennai map.** 31 trips counted: path green after 19 s at most, never closed before the crossing, 0 s at red, green ended 1.5 s after each crossing. Standing behind vehicles although green: 0.6 s light, 2.5 s medium, 31 s in a jam. 123 tests pass, 1 skipped. Run `python -m pytest tests/test_organ.py` once on the laptop for Chennai.

Cost: cross roads on the path wait until the ambulance has crossed them.

## Our sensor idea
- Camera on the signal pole. Radars in the median, one per 200 m of road, serving both directions.
- The camera sees the near queue. Radar 1 says "standing", radar 2 says "clear", so the queue ends in radar 1's section. Camera and radar distance are combined by confidence into one estimate.
- The green for an ambulance starts early enough for that queue to clear first: T_on = ETA - (rest of the phase + yellow + all-red + queue clearing + 5 s).
- Queue clearing in our 3D model: 4 s + 0.55 s per metre (996 simulated queues, drivers reacting after about 1 s). Not measured on a road.
- Modelled only. No camera or radar is connected.

## Convoy sum
Cars = (length + gap) / (car + gap), rounded down. (150 + 4) / (4.7 + 4) = 17.7, so 17 cars, 143.9 m long. 4.7 m is our assumed car length.

## Is it new?
Say: "We did not find this exact combination: camera at the pole, a radar chain along the road, and an early green timed from the queue end." Never say "first in the world". Related work exists: US patent 10,140,855 (fusing sensors for traffic detection), a 2024 IET paper on emergency-vehicle priority that considers queue spillback, research on roadside radar queue estimation, and Bitsensing (camera plus radar products).

## How organ corridors work in India
- The organ allocation body (NOTTO, ROTTO or SOTTO) triggers the green corridor, and a police nodal officer may be appointed (Health Ministry / NOTTO procedure, Aug 2024).
- Traffic police hold and switch the signals along a planned route. In Chennai the police control room is informed and a pilot vehicle leads.
- Our request, acceptance and green path copy that. Our control-room login stands in for the police and NOTTO side. It is not connected to them.
