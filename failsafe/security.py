"""Signed requests for the driver app.

What this gives you (and what it does not):
  * login with driver id + PIN gives a SESSION KEY that is never sent again
  * every request carries session id, timestamp, nonce and an HMAC-SHA256
    signature over method, path, body hash, timestamp and nonce
  * server rejects: unknown session, expired session, stale timestamp
    (more than 30 s off), replayed nonce, wrong signature (e.g. edited body)
  * every accept / reject goes into an audit log

Demo limits, be honest about them in the pitch:
  * the demo runs on plain HTTP, so the login step could be sniffed. A real
    deployment needs TLS and per-driver credentials issued by the control room.
  * driver PINs below are demo values.
  * the control room buttons on the dashboard are not authenticated in the demo.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from collections import OrderedDict
from typing import Callable, Dict, List, Optional, Tuple

DEMO_DRIVERS = {"AMB-101": "4821", "AMB-102": "7345", "VIP-001": "9021",
                "CAM-J1": "6612"}     # CAM-J1 is the vision process of junction J1, not a person
TIMESTAMP_WINDOW_S = 30
SESSION_TTL_S = 3600
NONCE_MEMORY = 500


def canonical(method: str, path: str, sid: str, ts: str, nonce: str, body: bytes) -> bytes:
    return "\n".join([method.upper(), path, sid, ts, nonce, hashlib.sha256(body).hexdigest()]).encode()


def sign(key: bytes, method: str, path: str, sid: str, ts: str, nonce: str, body: bytes) -> str:
    return hmac.new(key, canonical(method, path, sid, ts, nonce, body), hashlib.sha256).hexdigest()


def make_headers(session: dict, method: str, path: str, body: bytes,
                 ts: Optional[float] = None, nonce: Optional[str] = None,
                 clock: Callable[[], float] = time.time) -> Dict[str, str]:
    """What the driver app does before every request (also used by tests)."""
    t = str(int(ts if ts is not None else clock()))
    n = nonce or secrets.token_hex(8)
    key = bytes.fromhex(session["key"])
    return {"x-session": session["sid"], "x-timestamp": t, "x-nonce": n,
            "x-signature": sign(key, method, path, session["sid"], t, n, body)}


class Security:
    def __init__(self, clock: Callable[[], float] = time.time, audit_path: Optional[str] = None,
                 drivers: Optional[Dict[str, str]] = None):
        self.clock = clock
        self.drivers = dict(drivers or DEMO_DRIVERS)
        self.sessions: Dict[str, dict] = {}
        self.audit_log: List[dict] = []
        self.audit_path = audit_path

    # ------------------------------------------------------------------ login
    def login(self, driver_id: str, pin: str) -> Optional[dict]:
        good = self.drivers.get(driver_id)
        ok = good is not None and hmac.compare_digest(good, str(pin))
        self.audit(driver_id or "?", "login", ok, "" if ok else "bad_credentials")
        if not ok:
            return None
        sid = secrets.token_hex(8)
        key = secrets.token_bytes(32)
        self.sessions[sid] = {"driver": driver_id, "key": key, "expires": self.clock() + SESSION_TTL_S,
                              "nonces": OrderedDict()}
        return {"sid": sid, "key": key.hex(), "driver": driver_id, "expires_in_s": SESSION_TTL_S}

    # ----------------------------------------------------------------- verify
    def verify(self, method: str, path: str, headers: Dict[str, str], body: bytes) -> Tuple[bool, str, str]:
        """Returns (ok, reason, driver). `headers` keys must be lower-case."""
        sid = headers.get("x-session", "")
        ts = headers.get("x-timestamp", "")
        nonce = headers.get("x-nonce", "")
        sig = headers.get("x-signature", "")
        if not (sid and ts and nonce and sig):
            return self._done("?", path, False, "missing_headers")
        s = self.sessions.get(sid)
        if s is None:
            return self._done("?", path, False, "unknown_session")
        who = s["driver"]
        now = self.clock()
        if now > s["expires"]:
            return self._done(who, path, False, "session_expired")
        try:
            age = abs(now - int(ts))
        except ValueError:
            return self._done(who, path, False, "bad_timestamp")
        if age > TIMESTAMP_WINDOW_S:
            return self._done(who, path, False, "stale_timestamp")
        want = sign(s["key"], method, path, sid, ts, nonce, body)
        if not hmac.compare_digest(want, sig):
            return self._done(who, path, False, "bad_signature")
        if nonce in s["nonces"]:                 # only checked AFTER the signature is valid
            return self._done(who, path, False, "replayed_nonce")
        s["nonces"][nonce] = now
        while len(s["nonces"]) > NONCE_MEMORY:
            s["nonces"].popitem(last=False)
        return self._done(who, path, True, "ok")

    def _done(self, who: str, path: str, ok: bool, reason: str) -> Tuple[bool, str, str]:
        self.audit(who, path, ok, reason)
        return ok, reason, who

    # ------------------------------------------------------------------ audit
    def audit(self, who: str, action: str, ok: bool, reason: str) -> None:
        # track updates are every second; keep them out of the log unless rejected
        if ok and action == "/api/track":
            return
        entry = {"time": time.strftime("%H:%M:%S", time.localtime(self.clock())),
                 "who": who, "action": action, "result": "ACCEPTED" if ok else "REJECTED", "reason": reason}
        self.audit_log.append(entry)
        del self.audit_log[:-200]
        if self.audit_path:
            try:
                with open(self.audit_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(entry) + "\n")
            except OSError:
                pass
