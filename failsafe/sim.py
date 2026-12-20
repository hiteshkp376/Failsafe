"""Simulation: wires every module together (world, sensors, controllers, safe
controllers, priority dispatch). The web server and the headless scenario
runner both drive this same object, so what you test is what you demo.

Data path for the ambulance (the part the demo is about):
  driver app -> signed request / signed GPS track -> server (security.py)
  -> Simulation.start_trip / gps_update
  -> dispatch: ETA per junction, signed PriorityUpdate -> each junction controller
  -> controller proposes a phase -> frame (UART format) -> safe controller -> lamps
"""
from __future__ import annotations

import os
import random
from typing import Callable, Dict, List, Optional

from .contracts import (APPROACHES, JUNCTIONS, PriorityUpdate, VisionCount, encode_frame)
from .controller import JunctionController
from .safe_controller import FLASH, SafeController
from .sensors import SensorSuite
from .world import END_X, JUNCTION_X, START_X, STOP_LINE_OFFSET, World

DT_MS = 500
DISPATCH_EVERY_MS = 1000
UPDATE_LIFETIME_MS = 5000
BATTERY_DRAIN_PER_S = 1.2
BATTERY_CHARGE_PER_S = 2.0
CAMERA_SHED_BELOW = 70.0     # battery % below which the camera is switched off
RADAR_SHED_BELOW = 35.0      # battery % below which the radar is switched off too


class Simulation:
    def __init__(self, seed: int = 1, mode: str = "adaptive"):
        self.server_key = os.urandom(32)
        self.priority_enabled = True
        self.gps_stale = False               # set by the server when the phone stops reporting
        self.mirror: Optional[Callable[[str, bytes], None]] = None   # e.g. serial link
        self.reset(seed, mode)

    # ------------------------------------------------------------------ setup
    def reset(self, seed: Optional[int] = None, mode: Optional[str] = None) -> None:
        if seed is not None:
            self.seed = seed
        if mode is not None:
            self.mode = mode
        self.world = World(self.seed)
        self.sensors = {j: SensorSuite(random.Random(self.seed * 31 + i)) for i, j in enumerate(JUNCTIONS)}
        self.ctrl = {j: JunctionController(j, self.server_key, self.mode) for j in JUNCTIONS}
        self.safe = {j: SafeController(now_ms=0) for j in JUNCTIONS}
        self.battery = {j: 100.0 for j in JUNCTIONS}
        self.grid = {j: True for j in JUNCTIONS}
        self.dead = {j: False for j in JUNCTIONS}
        self.events: List[dict] = []
        self.trips: List[dict] = self.trips if hasattr(self, "trips") else []
        self.trip: Optional[dict] = None
        self.vision_in: Dict[tuple, tuple] = {}   # (junction, approach) -> (queue estimate, t_ms, confidence)
        self.vision_seen: set = set()             # junctions that have ever had a live vision feed
        self.dispatch_seq = 0
        self._gps_warned = False
        self.last_dispatch_ms = -10**9
        self._prev_flash = {j: True for j in JUNCTIONS}
        self._prev_power = {j: "grid" for j in JUNCTIONS}
        self.audit: List[dict] = self.audit if hasattr(self, "audit") else []
        self.log(0, "simulation reset" + f" (seed {self.seed}, {self.mode})")

    def log(self, t_ms: int, text: str, kind: str = "info") -> None:
        self.events.append({"t": round(t_ms / 1000.0, 1), "text": text, "kind": kind})
        del self.events[:-80]

    # ----------------------------------------------------------------- faults
    def _targets(self, junction: str) -> List[str]:
        return list(JUNCTIONS) if junction in ("all", None, "") else [junction]

    def set_fault(self, kind: str, value: str, junction: str = "all") -> str:
        t = self.world.t_ms
        if kind not in ("camera", "radar", "power", "controller"):
            return "unknown fault"
        for j in self._targets(junction):
            if j not in JUNCTIONS:
                return "unknown junction"
            if kind == "camera" and value in ("ok", "degraded", "blind"):
                self.sensors[j].camera = value
            elif kind == "radar" and value in ("ok", "fail"):
                self.sensors[j].radar = value
            elif kind == "power" and value in ("grid", "battery"):
                self.grid[j] = value == "grid"
            elif kind == "controller" and value in ("ok", "dead"):
                self.dead[j] = value == "dead"
            else:
                return "bad value"
        self.log(t, f"FAULT INJECTED: {kind} = {value} ({junction})", "fault")
        return "ok"

    def clear_faults(self) -> None:
        for j in JUNCTIONS:
            self.sensors[j].camera, self.sensors[j].radar = "ok", "ok"
            self.grid[j] = True
            self.dead[j] = False
        self.log(self.world.t_ms, "all faults cleared", "fault")

    def set_override(self, junction: str, phase: Optional[str], seconds: int = 30) -> None:
        for j in self._targets(junction):
            self.ctrl[j].set_override(phase, self.world.t_ms, seconds)

    # ------------------------------------------------------------------ vision
    def inject_vision(self, vc: VisionCount) -> None:
        """Real detector counts replace the modelled camera for that approach
        (while fresh, 3 s). If the camera is blind/off the override is ignored."""
        if vc.junction not in JUNCTIONS or vc.approach not in APPROACHES:
            raise ValueError("unknown junction/approach")
        q = vc.count if vc.queued is None else vc.queued
        self.vision_in[(vc.junction, vc.approach)] = (q, self.world.t_ms, vc.confidence)
        self.vision_seen.add(vc.junction)

    # ------------------------------------------------------------------ trips
    def start_trip(self, source: str = "sim", severity: int = 2, etype: str = "Cardiac",
                   who: str = "AMB-101") -> Optional[str]:
        if self.trip and not self.world.amb["finished"]:
            return "a trip is already running"
        if severity not in (1, 2, 3):
            return "bad severity"
        if source not in ("sim", "gps"):
            return "bad source"
        self.world.start_ambulance("sim" if source == "sim" else "gps")
        if source == "gps":
            self.world.amb["x"] = START_X
        rid = f"R{len(self.trips) + 1:03d}-{self.world.t_ms // 1000}"
        self.trip = {"id": rid, "severity": severity, "etype": etype, "source": source,
                     "priority": self.priority_enabled, "who": who, "seq": 0}
        self.last_dispatch_ms = -10**9
        self.log(self.world.t_ms,
                 f"TRIP {rid}: {etype}, severity {severity}, driver {who}, "
                 f"priority {'ON' if self.priority_enabled else 'OFF (comparison run)'}", "trip")
        return None

    def cancel_trip(self, reason: str = "cancelled") -> None:
        if not self.trip:
            return
        self._send_update(self.world.t_ms, cancel=True)
        self.world.amb["active"] = False
        self.log(self.world.t_ms, f"trip {self.trip['id']} {reason}", "trip")
        self.trip = None

    def gps_update(self, x: float, v: float) -> None:
        self.world.set_gps_x(x, v)

    def _send_update(self, now: int, cancel: bool = False) -> None:
        trip, amb = self.trip, self.world.amb
        if not trip:
            return
        speed = max(amb["v"], 8.0)
        eta = {j: round(max(0.0, (JUNCTION_X[j] - STOP_LINE_OFFSET - amb["x"]) / speed), 1) for j in JUNCTIONS}
        passed = [j for j in JUNCTIONS if amb["x"] > JUNCTION_X[j] + 15.0]
        self.dispatch_seq += 1
        upd = PriorityUpdate(
            request_id=trip["id"], seq=self.dispatch_seq, route=list(JUNCTIONS), eta_s=eta,
            approach={j: "W" for j in JUNCTIONS}, passed=passed, severity=trip["severity"],
            etype=trip["etype"], expiry_ms=now + UPDATE_LIFETIME_MS, cancel=cancel).sign(self.server_key)
        for j in JUNCTIONS:
            if self.dead[j]:
                continue           # that processor is down; it cannot receive
            self.ctrl[j].receive(upd, now)

    # ------------------------------------------------------------------- step
    def step(self) -> None:
        now = self.world.t_ms
        dt = DT_MS / 1000.0

        # power model
        for j in JUNCTIONS:
            if self.grid[j]:
                self.battery[j] = min(100.0, self.battery[j] + BATTERY_CHARGE_PER_S * dt)
            else:
                self.battery[j] = max(10.0, self.battery[j] - BATTERY_DRAIN_PER_S * dt)
            mode = "grid" if self.grid[j] else ("battery-full" if self.battery[j] >= CAMERA_SHED_BELOW
                                                else "battery-no-camera" if self.battery[j] >= RADAR_SHED_BELOW
                                                else "battery-lamps-only")
            if mode != self._prev_power[j]:
                self.log(now, f"{j}: power {self._prev_power[j]} -> {mode} (battery {self.battery[j]:.0f} %)", "fault")
                self._prev_power[j] = mode

        # priority dispatch
        if self.trip:
            amb = self.world.amb
            if amb["finished"]:
                t = (amb["t_end"] - amb["t_start"]) / 1000.0
                rec = {"id": self.trip["id"], "priority": self.trip["priority"], "time_s": round(t, 1),
                       "waited_s": round(amb["waited_s"], 1), "severity": self.trip["severity"],
                       "source": self.trip["source"], "mode": self.mode}
                self.trips.append(rec)
                del self.trips[:-10]
                self.log(now, f"TRIP {rec['id']} finished in {t:.0f} s, crawling/stopped {amb['waited_s']:.0f} s, "
                              f"priority {'ON' if rec['priority'] else 'OFF'}", "trip")
                self._send_update(now, cancel=True)
                self.trip = None
            elif self.trip["source"] == "gps" and self.gps_stale:
                if not self._gps_warned:
                    self.log(now, "GPS updates stopped: no new priority updates sent, junctions will release", "fault")
                    self._gps_warned = True
            elif self.trip["priority"] and now - self.last_dispatch_ms >= DISPATCH_EVERY_MS:
                self._gps_warned = False
                first = self.last_dispatch_ms < 0
                self._send_update(now)
                self.last_dispatch_ms = now
                if first:
                    self.log(now, "route + ETAs sent (signed) to processors J1, J2, J3", "trip")

        # controllers -> safe controllers
        for j in JUNCTIONS:
            safe = self.safe[j]
            if not self.dead[j]:
                cam_ok = self.battery[j] >= CAMERA_SHED_BELOW or self.grid[j]
                radar_ok = self.battery[j] >= RADAR_SHED_BELOW or self.grid[j]
                pkg = self.sensors[j].read(self.world.true_queues(j), cam_ok, radar_ok)
                if self.sensors[j].camera == "ok" and cam_ok and j in self.vision_seen:
                    # a real detector feeds this junction: it replaces the modelled camera.
                    # Silence from it (blind frame, clip ended) means the camera is blind.
                    fresh = [self.vision_in[(j, a)] for a in APPROACHES
                             if (j, a) in self.vision_in and now - self.vision_in[(j, a)][1] <= 3000]
                    if fresh:
                        for a in APPROACHES:
                            v = self.vision_in.get((j, a))
                            if v and now - v[1] <= 3000:
                                pkg["readings"][a]["cam"] = float(v[0])
                        pkg["conf"]["cam"] = min(pkg["conf"]["cam"], min(f[2] for f in fresh))
                    else:
                        for a in APPROACHES:
                            pkg["readings"][a]["cam"] = None
                        pkg["conf"]["cam"] = 0.0
                frame = self.ctrl[j].step(now, pkg, safe, self.world.blocked(j))
                data = encode_frame(frame)
                safe.handle_bytes(now, data)
                if self.mirror:
                    self.mirror(j, data)
            safe.tick(now)
            is_flash = safe.state == FLASH
            if is_flash != self._prev_flash[j]:
                self.log(now, f"{j}: safe controller {'-> FLASHING (no heartbeat from processor)' if is_flash else 'resumed from flashing via all-red'}",
                         "fault" if is_flash else "info")
                self._prev_flash[j] = is_flash
            for t_ms, text in self.ctrl[j].drain_events():
                self.log(t_ms, text, "ctrl")

        self.world.step(DT_MS, {j: self.safe[j].lamps() for j in JUNCTIONS})

    def run(self, seconds: float) -> None:
        for _ in range(int(seconds * 1000 / DT_MS)):
            self.step()

    # --------------------------------------------------------------- snapshot
    def snapshot(self) -> dict:
        now = self.world.t_ms
        amb = self.world.amb
        js = []
        for j in JUNCTIONS:
            s, c = self.safe[j], self.ctrl[j]
            st = c.status(now)
            rung = "D" if s.state == FLASH else st["rung"]
            js.append({
                "id": j, "x": JUNCTION_X[j], "lamps": s.lamps(), "state": s.state, "phase": s.phase,
                "rung": rung, "rung_why": "safe controller flashing: processor silent" if rung == "D" else st["rung_why"],
                "why": st["why"], "queue_est": st["queue_est"], "queue_true": {a: round(v, 1) for a, v in self.world.q[j].items()},
                "tail_on": st["tail_on"], "priority_state": st["priority_state"], "eta_s": st["eta_s"],
                "override": st["override"], "battery": round(self.battery[j]),
                "grid": self.grid[j], "camera": self.sensors[j].camera, "radar": self.sensors[j].radar,
                "dead": self.dead[j], "blocked": self.world.blocked(j), "report": s.report(),
            })
        w = self.world
        return {
            "t": round(now / 1000.0, 1), "mode": self.mode, "seed": self.seed,
            "priority_enabled": self.priority_enabled, "demand": w.demand,
            "junctions": js,
            "ambulance": {"active": amb["active"], "x": round(amb["x"], 1), "v": round(amb["v"], 1),
                          "finished": amb["finished"], "source": amb["mode"],
                          "start_x": START_X, "end_x": END_X,
                          "trip": ({k: self.trip[k] for k in ("id", "severity", "etype", "priority", "who", "source")}
                                   if self.trip else None)},
            "metrics": {"avg_wait_per_crossing_s": round(w.delay_veh_s / max(w.crossings, 1.0), 1),
                        "max_queue": round(w.max_queue, 1), "crossings": int(w.crossings)},
            "trips": list(self.trips[-6:]), "events": self.events[-40:], "audit": self.audit[-15:],
        }
