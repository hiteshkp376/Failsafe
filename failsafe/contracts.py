"""Message contracts shared by every module (Hour-0 agreement).

Everything that crosses a module boundary is defined here, so each module can
be built and tested alone against fake data and then plugged in.

Times: all "ms" values are SIMULATION milliseconds (or device milliseconds on
the STM32). Wall-clock time is used only for request signing (security.py).
"""
from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

APPROACHES = ("N", "E", "S", "W")          # side the traffic comes FROM
PHASES = ("EW", "NS")                       # EW = E and W approaches green
PHASE_APPROACHES = {"EW": ("E", "W"), "NS": ("N", "S")}
JUNCTIONS = ("J1", "J2", "J3")
RUNGS = ("A", "B", "C", "D")               # fallback ladder, D = flashing


def other_phase(phase: str) -> str:
    return "NS" if phase == "EW" else "EW"


def approach_phase(approach: str) -> str:
    return "EW" if approach in ("E", "W") else "NS"


# --------------------------------------------------------------------------
# Vision -> controller
# --------------------------------------------------------------------------
@dataclass
class VisionCount:
    junction: str
    approach: str
    t_ms: int
    count: int           # vehicles inside the approach zone
    occupancy: float     # 0..1 share of zone area covered
    confidence: float    # 0..1
    queued: Optional[int] = None   # vehicles in the zone that have stopped (needs the tracker); None = unknown

    def to_json(self) -> str:
        return json.dumps(asdict(self), separators=(",", ":"))

    @staticmethod
    def from_json(s: str) -> "VisionCount":
        d = json.loads(s)
        v = VisionCount(**d)
        if v.approach not in APPROACHES:
            raise ValueError("bad approach")
        if not (0.0 <= v.confidence <= 1.0):
            raise ValueError("bad confidence")
        if v.count < 0 or (v.queued is not None and not (0 <= v.queued <= v.count)):
            raise ValueError("bad count")
        return v


# --------------------------------------------------------------------------
# Server -> controller (signed with the server<->controller key)
# --------------------------------------------------------------------------
@dataclass
class PriorityUpdate:
    request_id: str
    seq: int                       # must increase, stale/replayed updates are dropped
    route: List[str]               # junction ids in travel order
    eta_s: Dict[str, float]        # seconds until the vehicle reaches each junction
    approach: Dict[str, str]       # approach the vehicle arrives from, per junction
    passed: List[str]              # junctions already cleared
    severity: int                  # 1 (low) .. 3 (critical)
    etype: str                     # emergency type, free text from the driver app
    expiry_ms: int                 # sim time after which this update is stale
    cancel: bool = False
    signature: str = ""

    def payload(self) -> bytes:
        d = asdict(self)
        d.pop("signature")
        return json.dumps(d, sort_keys=True, separators=(",", ":")).encode()

    def sign(self, key: bytes) -> "PriorityUpdate":
        self.signature = hmac.new(key, self.payload(), hashlib.sha256).hexdigest()
        return self

    def verify(self, key: bytes) -> bool:
        good = hmac.new(key, self.payload(), hashlib.sha256).hexdigest()
        return hmac.compare_digest(good, self.signature or "")


# --------------------------------------------------------------------------
# Controller -> safe controller (UART frame)
# --------------------------------------------------------------------------
@dataclass
class Frame:
    seq: int
    phase: str
    min_green_ms: int
    max_green_ms: int


def _xor(body: str) -> int:
    c = 0
    for ch in body.encode():
        c ^= ch
    return c


def encode_frame(f: Frame) -> bytes:
    """ASCII frame:  $F,<seq>,<phase>,<min_green_ms>,<max_green_ms>*<XOR hex>\\n

    ASCII on purpose: you can read it in a serial terminal, and the C parser on
    the STM32 is about 30 lines.
    """
    body = f"F,{f.seq},{f.phase},{f.min_green_ms},{f.max_green_ms}"
    return f"${body}*{_xor(body):02X}\n".encode()


def decode_frame(data: bytes) -> Optional[Frame]:
    """Return a Frame, or None if the bytes are malformed or the checksum fails."""
    try:
        s = data.decode("ascii").strip()
        if not s.startswith("$") or "*" not in s:
            return None
        body, chk = s[1:].rsplit("*", 1)
        if len(chk) != 2 or any(c not in "0123456789abcdefABCDEF" for c in chk) or int(chk, 16) != _xor(body):
            return None
        tag, seq, phase, mn, mx = body.split(",")
        if tag != "F" or phase not in PHASES:
            return None
        # strict numbers (1..9 ASCII digits): int() alone would also accept " 5" or "+5",
        # and the C parser on the board must accept exactly the same frames
        if any(not (1 <= len(x) <= 9 and all(c in "0123456789" for c in x)) for x in (seq, mn, mx)):
            return None
        f = Frame(int(seq), phase, int(mn), int(mx))
        if f.seq < 0 or f.min_green_ms < 0 or f.max_green_ms < 0:
            return None
        return f
    except (ValueError, UnicodeDecodeError):
        return None
