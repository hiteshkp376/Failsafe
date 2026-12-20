"""A small traffic world for the demo: 3 junctions on an east-west corridor.

THIS IS A TOY MODEL, NOT SUMO. It exists so the whole chain (tracking ->
controller -> safe controller -> lamps) runs on any laptop with no installs.
Real evidence for the pitch should come from the SUMO runs. Numbers printed by
this model are for checking the logic only and must not be quoted as results.

Model:
  * each approach has a queue (vehicles) fed by random arrivals
  * when its lamp is green, the queue discharges at 0.5 veh/s after 2 s lost time
  * flow from one junction reaches the next after a travel delay
  * if the next junction's approach is full (>= 26 vehicles) the exit is blocked
  * one ambulance drives the corridor; it stops at red, filters slowly through
    a queue, and goes at full speed when the way is clear
"""
from __future__ import annotations

import math
import random
from collections import deque
from typing import Deque, Dict, List, Optional, Tuple

from .contracts import APPROACHES, JUNCTIONS

JUNCTION_X = {"J1": 0.0, "J2": 400.0, "J3": 800.0}   # metres along the corridor
START_X, END_X = -250.0, 1050.0
STOP_LINE_OFFSET = 10.0
LINK_DELAY_MS = 40000
SAT_FLOW = 0.5            # vehicles per second while green
LOST_TIME_MS = 2000
SPILL_Q = 26.0
AMB_V_FREE = 14.0         # m/s (about 50 km/h)
AMB_V_FILTER = 5.0        # m/s through a queue
AMB_ACC, AMB_DEC = 3.0, 4.0
M_PER_VEH = 5.5

BASE_RATE = {"main": 0.16, "cross": 0.13, "side": 0.04}   # veh/s per approach


class World:
    def __init__(self, seed: int = 1):
        self.rng = random.Random(seed)
        self.demand = 1.0
        self.rates = dict(BASE_RATE)       # veh/s per approach; change to model another demand pattern
        self.q: Dict[str, Dict[str, float]] = {j: {a: 6.0 if a in "EW" else 3.0 for a in APPROACHES} for j in JUNCTIONS}
        self.green_age_ms: Dict[str, Dict[str, int]] = {j: {a: 0 for a in APPROACHES} for j in JUNCTIONS}
        # delay lines: eastbound J1.W -> J2.W -> J3.W, westbound J3.E -> J2.E -> J1.E
        self.links: Dict[Tuple[str, str], Deque[Tuple[int, float]]] = {
            ("J1", "J2"): deque(), ("J2", "J3"): deque(),
            ("J3", "J2"): deque(), ("J2", "J1"): deque()}
        self.t_ms = 0
        self.delay_veh_s = 0.0
        self.crossings = 0.0
        self.max_queue = 0.0
        self.amb: Dict = {"active": False, "x": START_X, "v": 0.0, "mode": "sim",
                          "finished": False, "waited_s": 0.0, "t_start": 0, "t_end": 0}

    # ----------------------------------------------------------------- helpers
    def _poisson(self, lam: float) -> int:
        # small-lambda Poisson via Knuth
        if lam <= 0:
            return 0
        L, k, p = math.exp(-lam), 0, 1.0
        while True:
            p *= self.rng.random()
            if p <= L:
                return k
            k += 1

    def true_queues(self, j: str) -> Dict[str, float]:
        return dict(self.q[j])

    def blocked(self, j: str) -> Dict[str, bool]:
        """Is the exit of each approach blocked by the next junction? (exit detector)"""
        b = {a: False for a in APPROACHES}
        if j == "J1":
            b["W"] = self.q["J2"]["W"] >= SPILL_Q
        elif j == "J2":
            b["W"] = self.q["J3"]["W"] >= SPILL_Q
            b["E"] = self.q["J1"]["E"] >= SPILL_Q
        elif j == "J3":
            b["E"] = self.q["J2"]["E"] >= SPILL_Q
        return b

    # -------------------------------------------------------------------- step
    def step(self, dt_ms: int, lamps: Dict[str, Dict[str, str]]) -> None:
        self.t_ms += dt_ms
        dt = dt_ms / 1000.0
        # 1. external arrivals
        for j in JUNCTIONS:
            for a in APPROACHES:
                if a in "EW":
                    boundary = (j == "J1" and a == "W") or (j == "J3" and a == "E")
                    rate = self.rates["main"] if boundary else self.rates["side"]
                else:
                    rate = self.rates["cross"]
                self.q[j][a] += self._poisson(rate * self.demand * dt)
        # 2. flow that has travelled between junctions
        for (src, dst), line in self.links.items():
            while line and line[0][0] <= self.t_ms:
                _, n = line.popleft()
                self.q[dst]["W" if JUNCTION_X[dst] > JUNCTION_X[src] else "E"] += n
        # 3. discharge
        blocked = {j: self.blocked(j) for j in JUNCTIONS}
        for j in JUNCTIONS:
            for a in APPROACHES:
                if lamps[j][a] == "G":
                    self.green_age_ms[j][a] += dt_ms
                    if self.green_age_ms[j][a] >= LOST_TIME_MS and not blocked[j][a]:
                        n = min(self.q[j][a], SAT_FLOW * dt)
                        # fractional vehicles carried in the float queue
                        self.q[j][a] -= n
                        self.crossings += n
                        if a in "EW":
                            self._forward(j, a, n)
                else:
                    self.green_age_ms[j][a] = 0
        # 4. delay bookkeeping
        tot = 0.0
        for j in JUNCTIONS:
            for a in APPROACHES:
                tot += self.q[j][a]
                self.max_queue = max(self.max_queue, self.q[j][a])
        self.delay_veh_s += tot * dt
        # 5. ambulance
        self._step_amb(dt, lamps)

    def _forward(self, j: str, a: str, n: float) -> None:
        nxt = None
        if a == "W":      # eastbound
            nxt = {"J1": "J2", "J2": "J3"}.get(j)
        else:             # westbound
            nxt = {"J3": "J2", "J2": "J1"}.get(j)
        if nxt:
            self.links[(j, nxt)].append((self.t_ms + LINK_DELAY_MS, n))

    # --------------------------------------------------------------- ambulance
    def start_ambulance(self, mode: str = "sim") -> None:
        self.amb = {"active": True, "x": START_X, "v": 0.0 if mode == "sim" else 0.0,
                    "mode": mode, "finished": False, "waited_s": 0.0,
                    "t_start": self.t_ms, "t_end": 0}

    def set_gps_x(self, x: float, v: float) -> None:
        a = self.amb
        if a["active"] and a["mode"] == "gps" and not a["finished"]:
            a["x"], a["v"] = x, v
            if x >= END_X:
                a["finished"], a["t_end"] = True, self.t_ms

    def _step_amb(self, dt: float, lamps: Dict[str, Dict[str, str]]) -> None:
        a = self.amb
        if not a["active"] or a["finished"] or a["mode"] != "sim":
            return
        x, v = a["x"], a["v"]
        v_target = AMB_V_FREE
        nxt = None
        for j in JUNCTIONS:
            if JUNCTION_X[j] - STOP_LINE_OFFSET > x - 0.01:
                nxt = j
                break
        if nxt:
            x_stop = JUNCTION_X[nxt] - STOP_LINE_OFFSET
            dist = x_stop - x
            lamp = lamps[nxt]["W"]
            qlen = min(self.q[nxt]["W"], 30.0) * M_PER_VEH
            if self.q[nxt]["W"] >= 1.0 and dist <= qlen + 5:
                v_target = AMB_V_FILTER
            if lamp in ("R", "Y") and not (lamp == "Y" and dist < 12):
                v_target = min(v_target, math.sqrt(max(0.0, 2 * AMB_DEC * max(dist - 0.5, 0.0))))
            elif lamp == "F":
                v_target = min(v_target, 3.0)
        if v < v_target:
            v = min(v_target, v + AMB_ACC * dt)
        else:
            v = max(v_target, v - AMB_DEC * dt)
        if v < 3.0:                        # crawling or stopped (under about 11 km/h)
            a["waited_s"] += dt
        x += v * dt
        a["x"], a["v"] = x, v
        if x >= END_X:
            a["finished"], a["t_end"] = True, self.t_ms
