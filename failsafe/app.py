"""Application logic behind the HTTP server (kept separate so tests can call it
directly, with no sockets). `handle()` takes a request and returns
(status, json-able dict).
"""
from __future__ import annotations

import json
import math
import threading
import time
from typing import Callable, Dict, Optional, Tuple

from . import geo
from .contracts import JUNCTIONS, VisionCount
from .security import Security, make_headers
from .sim import Simulation
from .world import END_X, START_X

SIGNED = {"/api/request", "/api/track", "/api/cancel", "/api/ping", "/api/vision"}
EMERGENCY_TYPES = ("Cardiac", "Accident", "Burns", "Maternity", "Stroke", "VIP escort")


def _num(v, lo: float, hi: float) -> float:
    f = float(v)
    if not math.isfinite(f) or f < lo or f > hi:
        raise ValueError("out of range")
    return f


class App:
    def __init__(self, seed: int = 1, audit_path: Optional[str] = None,
                 clock: Callable[[], float] = time.time):
        self.lock = threading.RLock()
        self.clock = clock
        self.sim = Simulation(seed)
        self.sec = Security(clock, audit_path)
        self.speed = 3.0
        self.anchor: Optional[Tuple[float, float]] = None
        self.hw = None                       # optional SerialMirror
        self._internal_session: Optional[dict] = None
        self.last_track_wall = 0.0

    # ------------------------------------------------------------- dispatcher
    def handle(self, method: str, path: str, headers: Dict[str, str], body: bytes) -> Tuple[int, dict]:
        try:
            with self.lock:
                if method == "GET" and path == "/api/state":
                    return 200, self.state()
                if method != "POST":
                    return 404, {"error": "not found"}
                if path == "/api/login":
                    d = json.loads(body or b"{}")
                    s = self.sec.login(str(d.get("driver_id", "")), str(d.get("pin", "")))
                    if not s:
                        return 401, {"error": "bad credentials"}
                    s["server_time"] = int(self.clock())
                    return 200, s
                if path in SIGNED:
                    ok, reason, who = self.sec.verify(method, path, headers, body)
                    if not ok:
                        self.sim.log(self.sim.world.t_ms, f"REJECTED request {path}: {reason}", "fault")
                        return 401, {"error": reason}
                    return self._signed(path, json.loads(body or b"{}"), who)
                if path == "/api/control":
                    return self._control(json.loads(body or b"{}"))
                return 404, {"error": "not found"}
        except (ValueError, TypeError, KeyError) as e:
            return 400, {"error": f"bad request: {e}"}

    # ---------------------------------------------------------------- signed
    def _signed(self, path: str, d: dict, who: str) -> Tuple[int, dict]:
        sim = self.sim
        if path == "/api/ping":
            return 200, {"ok": True}
        if path == "/api/vision":
            if not who.startswith("CAM-"):
                return 403, {"error": "only camera devices may post counts"}
            vc = VisionCount.from_json(json.dumps(d))
            if who != f"CAM-{vc.junction}":
                return 403, {"error": "device not allowed for this junction"}
            sim.inject_vision(vc)
            return 200, {"ok": True}
        if path in ("/api/request", "/api/cancel", "/api/track") and who.startswith("CAM-"):
            return 403, {"error": "camera devices cannot start or track trips"}
        if path == "/api/request":
            etype = str(d.get("etype", ""))
            if etype not in EMERGENCY_TYPES:
                return 400, {"error": "unknown emergency type"}
            sev = int(d.get("severity", 0))
            err = sim.start_trip(str(d.get("source", "sim")), sev, etype, who)
            if err:
                return 409, {"error": err}
            self.anchor = None
            self.last_track_wall = self.clock()
            return 200, {"ok": True, "request_id": sim.trip["id"], "route": list(JUNCTIONS)}
        if path == "/api/cancel":
            sim.cancel_trip("cancelled by driver")
            return 200, {"ok": True}
        if path == "/api/track":
            trip = sim.trip
            if not trip or trip["source"] != "gps":
                return 409, {"error": "no GPS trip running"}
            lat, lon = _num(d["lat"], -90, 90), _num(d["lon"], -180, 180)
            v = _num(d.get("speed_mps", 0), 0, 80)
            if d.get("anchor"):
                self.anchor = (lat, lon)
            if self.anchor:
                x, off = geo.latlon_to_x(lat, lon, self.anchor[0], self.anchor[1], START_X)
            else:
                x, off = geo.latlon_to_x(lat, lon)
            if off > geo.MAX_OFF_ROUTE_M:
                return 422, {"error": "off_route", "off_route_m": round(off)}
            x = max(START_X - 100.0, min(END_X + 50.0, x))
            sim.gps_update(x, v)
            self.last_track_wall = self.clock()
            return 200, {"x": round(x, 1), "off_route_m": round(off, 1)}
        return 404, {"error": "not found"}

    # --------------------------------------------------------------- control
    def _internal(self, path: str, obj: dict, driver: str = "AMB-101") -> Tuple[int, dict]:
        """Dashboard buttons that act as the driver go through the SAME signed path."""
        s = self._internal_session
        if s is None or s["driver"] != driver or s["sid"] not in self.sec.sessions:
            s = self.sec.login(driver, self.sec.drivers[driver])
            self._internal_session = s
        body = json.dumps(obj).encode()
        h = make_headers(s, "POST", path, body, clock=self.clock)
        return self.handle("POST", path, h, body)

    def _control(self, d: dict) -> Tuple[int, dict]:
        sim, a = self.sim, d.get("action")
        if a == "reset":
            sim.reset(int(d.get("seed", sim.seed)), d.get("mode") or sim.mode)
            self.anchor = None
        elif a == "speed":
            self.speed = _num(d["value"], 0, 10)
        elif a == "fault":
            r = sim.set_fault(str(d["kind"]), str(d["value"]), str(d.get("junction", "all")))
            if r != "ok":
                return 400, {"error": r}
        elif a == "clear_faults":
            sim.clear_faults()
        elif a == "override":
            ph = d.get("phase")
            if ph not in (None, "EW", "NS"):
                return 400, {"error": "bad phase"}
            sim.set_override(str(d.get("junction", "all")), ph, int(_num(d.get("seconds", 30), 1, 300)))
        elif a == "priority":
            sim.priority_enabled = bool(d["value"])
            sim.log(sim.world.t_ms, f"ambulance priority {'ENABLED' if sim.priority_enabled else 'DISABLED (comparison run)'}")
        elif a == "demand":
            sim.world.demand = _num(d["value"], 0.2, 2.5)
            sim.log(sim.world.t_ms, f"demand x{sim.world.demand:g}")
        elif a == "demo_trip":
            return self._internal("/api/request", {"etype": str(d.get("etype", "Cardiac")),
                                                   "severity": int(d.get("severity", 3)), "source": "sim"})
        elif a == "cancel":
            sim.cancel_trip("cancelled from control room")
        elif a == "attack":
            return 200, self._attack(str(d.get("kind", "")))
        else:
            return 400, {"error": "unknown action"}
        return 200, {"ok": True}

    # ------------------------------------------------------- attack demo
    def _attack(self, kind: str) -> dict:
        """Live demo of the security checks, using a harmless /api/ping."""
        s = self.sec.login("AMB-101", self.sec.drivers["AMB-101"])
        body = json.dumps({"ping": 1}).encode()
        path = "/api/ping"
        good = make_headers(s, "POST", path, body, clock=self.clock)
        if kind == "unsigned":
            code, r = self.handle("POST", path, {}, body)
        elif kind == "tampered":
            code, r = self.handle("POST", path, good, json.dumps({"ping": 2}).encode())
        elif kind == "stale":
            old = make_headers(s, "POST", path, body, ts=self.clock() - 120, clock=self.clock)
            code, r = self.handle("POST", path, old, body)
        elif kind == "replay":
            self.handle("POST", path, good, body)             # first one is accepted
            code, r = self.handle("POST", path, good, body)   # exact copy is not
        elif kind == "forged":
            fake = dict(good)
            fake["x-signature"] = "0" * 64
            code, r = self.handle("POST", path, fake, body)
        else:
            return {"error": "unknown attack"}
        return {"ok": True, "status": code, "result": r}

    def before_step(self) -> None:
        """Called by the sim loop each tick: has the phone gone quiet?"""
        trip = self.sim.trip
        self.sim.gps_stale = bool(trip and trip["source"] == "gps" and
                                  self.clock() - self.last_track_wall > 5.0)

    # ----------------------------------------------------------------- state
    def state(self) -> dict:
        s = self.sim.snapshot()
        s["audit"] = self.sec.audit_log[-12:]
        s["speed"] = self.speed
        s["hardware"] = self.hw.status() if self.hw else None
        return s
