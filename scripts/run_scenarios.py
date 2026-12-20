"""Headless scenario runner: same code as the demo, no web server.

    python scripts/run_scenarios.py            # 5 seeds, prints a table
    python scripts/run_scenarios.py --seeds 10 --minutes 20

WARNING: this uses the toy traffic world in failsafe/world.py, not SUMO.
Use it to check that the logic behaves (adaptive beats fixed, priority helps,
fallback keeps working). Do NOT quote these numbers as results; quote the
SUMO runs for that.
"""
import argparse
import os
import statistics as st
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from failsafe.sim import Simulation  # noqa: E402


def run(seed, mode, minutes, priority, faults=(), demand=1.0, trips_at=(120, 420), rates=None):
    sim = Simulation(seed=seed, mode=mode)
    if rates:
        sim.world.rates.update(rates)
    sim.priority_enabled = priority
    sim.world.demand = demand
    horizon = int(minutes * 60)
    for t in range(0, horizon):
        for (at, kind, val) in faults:
            if t == at:
                sim.set_fault(kind, val)
        if t in trips_at and not sim.trip:
            sim.start_trip("sim", 3, "Cardiac")
        sim.run(1)
    m = sim.snapshot()["metrics"]
    trips = [x["time_s"] for x in sim.trips]
    flash = sum(1 for e in sim.events if "FLASHING" in e["text"] and "->" in e["text"])
    return m["avg_wait_per_crossing_s"], m["max_queue"], (st.mean(trips) if trips else float("nan")), flash


SCEN = [
    ("Fixed-time baseline",              dict(mode="fixed", priority=False)),
    ("Fixed-time + ambulance (no help)", dict(mode="fixed", priority=False)),
    ("Adaptive, no priority",            dict(mode="adaptive", priority=False)),
    ("Adaptive + ambulance priority",    dict(mode="adaptive", priority=True)),
    ("Adaptive, camera blind 5 min",     dict(mode="adaptive", priority=True, faults=[(60, "camera", "blind"), (360, "camera", "ok")])),
    ("Adaptive, camera + radar dead",    dict(mode="adaptive", priority=True, faults=[(60, "camera", "blind"), (60, "radar", "fail")])),
    ("Fixed-time, main road heavy",     dict(mode="fixed", priority=False, rates={"main": 0.26, "cross": 0.06})),
    ("Adaptive, main road heavy",       dict(mode="adaptive", priority=True, rates={"main": 0.26, "cross": 0.06})),
    ("Adaptive, peak demand x1.5",       dict(mode="adaptive", priority=True, demand=1.5)),
    ("Fixed-time, peak demand x1.5",     dict(mode="fixed", priority=False, demand=1.5)),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5)
    ap.add_argument("--minutes", type=float, default=12)
    a = ap.parse_args()
    print(f"toy-world check, {a.seeds} seeds, {a.minutes:g} min each, 2 ambulance trips per run\n")
    print("| Scenario | Avg wait per crossing (s) | Max queue | Ambulance trip (s) |")
    print("|---|---|---|---|")
    for name, kw in SCEN:
        rs = [run(s, minutes=a.minutes, **kw) for s in range(1, a.seeds + 1)]
        w = st.mean(r[0] for r in rs)
        q = st.mean(r[1] for r in rs)
        t = st.mean(r[2] for r in rs)
        print(f"| {name} | {w:.1f} | {q:.1f} | {t:.1f} |")


if __name__ == "__main__":
    main()
