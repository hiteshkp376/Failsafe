"""Junction controller (the "processor" at each junction).

Every half second it:
  1. fuses camera + radar into a queue estimate per approach
  2. decides which rung of the fallback ladder it is on (A / B / C)
  3. checks for a verified priority update (ambulance / escort) from the server
  4. picks the phase it WANTS and sends a frame to the safe controller

It only ever PROPOSES. The safe controller decides what the lamps do.

Decision order (first match wins):
  manual override  >  ambulance priority  >  fixed-time (rung C)  >  adaptive (rung A/B)
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .contracts import (APPROACHES, PHASE_APPROACHES, Frame, PriorityUpdate,
                        approach_phase, other_phase)
from .safe_controller import ALLRED, FLASH, GREEN, YELLOW, SafeController
from .sensors import Fusion, rung_for

MIN_GREEN_MS = 12000
MAX_GREEN_MS = {"A": 45000, "B": 30000}
FIXED_PLAN_MS = {"EW": 30000, "NS": 20000}
HARD_MAX_MS = 90000
HOLD_CAP_S = {1: 25, 2: 40, 3: 60}      # longest cross-traffic hold per severity
DISCHARGE_S_PER_VEH = 2.0               # saturation headway used for pre-clear timing
RUNG_STEP_UP_MS = 10000                 # sensors must stay healthy this long to step up
GAP_OUT_Q = 3.0                         # current approaches this empty -> give way
SWITCH_MIN_Q = 9.0                      # do not switch for fewer waiting vehicles than this
TAIL_Q = 14                             # queue tail sensor ("limit line") trips above this
TAIL_HOLD_MS = 6000
RANK = {"A": 0, "B": 1, "C": 2}


class JunctionController:
    def __init__(self, jid: str, server_key: bytes, mode: str = "adaptive"):
        self.jid = jid
        self.key = server_key
        self.mode = mode                      # "adaptive" | "fixed"
        self.fusion = Fusion()
        self.rung = "A"
        self.rung_why = ""
        self._improve_since: Optional[int] = None

        self.seq = 0
        self.q_est: Dict[str, Optional[float]] = {a: None for a in APPROACHES}
        self.tail_since: Dict[str, Optional[int]] = {a: None for a in APPROACHES}
        self.tail_on: Dict[str, bool] = {a: False for a in APPROACHES}

        self.pr: Optional[PriorityUpdate] = None
        self.pr_rx_ms = 0
        self.pr_state = "none"                # none | armed | preclearing | holding | recovering | capped
        self.hold_start: Optional[int] = None
        self.capped_ids: set = set()
        self.recover_until = 0
        self.last_req_id: Optional[str] = None

        self.override: Optional[Tuple[str, int]] = None   # (phase, until_ms)
        self.why = "starting"
        self.events: List[Tuple[int, str]] = []

    # ---------------------------------------------------------------- events
    def _ev(self, now_ms: int, text: str) -> None:
        self.events.append((now_ms, f"{self.jid}: {text}"))

    def drain_events(self) -> List[Tuple[int, str]]:
        ev, self.events = self.events, []
        return ev

    # ----------------------------------------------------- server -> controller
    def receive(self, update: PriorityUpdate, now_ms: int) -> Tuple[bool, str]:
        """Accept a priority update only if it is signed, fresh and in order."""
        if not update.verify(self.key):
            self._ev(now_ms, "REJECTED priority update: bad signature")
            return False, "bad_signature"
        if now_ms > update.expiry_ms:
            return False, "expired"
        if update.request_id == self.last_req_id and update.seq <= (self.pr.seq if self.pr else -1):
            return False, "old_seq"
        if update.request_id != self.last_req_id:
            self.last_req_id = update.request_id
            self.hold_start = None
            self.pr_state = "none"
        self.pr = update
        self.pr_rx_ms = now_ms
        return True, "ok"

    def set_override(self, phase: Optional[str], now_ms: int, seconds: int = 30) -> None:
        if phase is None:
            self.override = None
            self._ev(now_ms, "manual override cleared")
        else:
            self.override = (phase, now_ms + seconds * 1000)
            self._ev(now_ms, f"MANUAL OVERRIDE: {phase} for {seconds} s")

    # ------------------------------------------------------------------ ladder
    def _update_rung(self, now_ms: int, conf: Dict[str, float]) -> None:
        target, why = rung_for(conf["cam"], conf["radar"])
        if RANK[target] > RANK[self.rung]:                  # worse: drop at once
            self._ev(now_ms, f"rung {self.rung} -> {target} ({why})")
            self.rung, self.rung_why, self._improve_since = target, why, None
        elif RANK[target] < RANK[self.rung]:                # better: wait, then one step
            if self._improve_since is None:
                self._improve_since = now_ms
            elif now_ms - self._improve_since >= RUNG_STEP_UP_MS:
                new = "ABC"[RANK[self.rung] - 1]
                self._ev(now_ms, f"rung {self.rung} -> {new} (sensors healthy for {RUNG_STEP_UP_MS // 1000} s)")
                self.rung, self.rung_why, self._improve_since = new, why, now_ms
        else:
            self._improve_since = None
            self.rung_why = why

    # --------------------------------------------------------------- tail sensor
    def _update_tail(self, now_ms: int) -> None:
        for a in APPROACHES:
            q = self.q_est[a] or 0
            if q >= TAIL_Q:
                if self.tail_since[a] is None:
                    self.tail_since[a] = now_ms
                self.tail_on[a] = now_ms - self.tail_since[a] >= TAIL_HOLD_MS
            else:
                self.tail_since[a] = None
                self.tail_on[a] = False

    # ---------------------------------------------------------------- priority
    def _priority_phase(self, now_ms: int, safe: SafeController) -> Optional[str]:
        pr = self.pr
        if pr is None or pr.cancel:
            if self.pr_state in ("holding", "preclearing"):
                self._ev(now_ms, "priority cancelled, recovering")
                self.recover_until = now_ms + 20000
            self.pr_state = "recovering" if now_ms < self.recover_until else "none"
            self.hold_start = None
            return None
        if now_ms > pr.expiry_ms:
            self._ev(now_ms, "lost tracking (update expired): priority released")
            self.pr = None
            self.hold_start = None
            self.pr_state = "none"
            return None
        if self.jid not in pr.route:
            return None
        if self.jid in pr.passed:
            if self.pr_state in ("holding", "preclearing", "armed"):
                self._ev(now_ms, "ambulance passed, handing back to adaptive (recovering)")
                self.recover_until = now_ms + 20000
            self.pr_state = "recovering" if now_ms < self.recover_until else "none"
            self.hold_start = None
            return None
        if pr.request_id in self.capped_ids:
            self.pr_state = "capped"
            return None

        eta = pr.eta_s[self.jid] - (now_ms - self.pr_rx_ms) / 1000.0
        appr = pr.approach[self.jid]
        need = approach_phase(appr)
        q = self.q_est.get(appr) or 0
        discharge = min(q * DISCHARGE_S_PER_VEH, 40.0)
        if safe.state == GREEN and safe.phase == need:
            lead = 0.0
        else:
            rem_min = max(0.0, MIN_GREEN_MS / 1000 - safe.green_elapsed_ms(now_ms) / 1000) \
                if safe.state == GREEN else 0.0
            lead = rem_min + safe.yellow_ms / 1000 + safe.all_red_ms / 1000 + discharge
        margin = 4 + 2 * pr.severity

        if self.hold_start is None:
            if eta > lead + margin:
                self.pr_state = "armed"
                return None
            self.hold_start = now_ms
            self._ev(now_ms, f"PRE-CLEAR {need} for {pr.etype} (severity {pr.severity}), ETA {eta:.0f} s")

        if now_ms - self.hold_start > HOLD_CAP_S[pr.severity] * 1000:
            self.capped_ids.add(pr.request_id)
            self.hold_start = None
            self.pr_state = "capped"
            self._ev(now_ms, f"hold cap {HOLD_CAP_S[pr.severity]} s reached: cross traffic released")
            return None
        self.pr_state = "holding" if (safe.state == GREEN and safe.phase == need) else "preclearing"
        return need

    # ---------------------------------------------------------------- adaptive
    def _pressure(self, phase: str, blocked: Dict[str, bool]) -> float:
        p = 0.0
        for a in PHASE_APPROACHES[phase]:
            q = self.q_est[a] or 0.0
            if self.tail_on[a]:
                q += 6.0                       # queue tail reached the limit line
            if blocked.get(a):
                q *= 0.3                       # exit blocked: do not feed the jam
            p += q
        return p

    def _adaptive_phase(self, now_ms: int, safe: SafeController, blocked: Dict[str, bool]) -> str:
        if safe.state == YELLOW:
            return safe.next_phase
        if safe.state in (ALLRED, FLASH):
            return safe.phase
        cur = safe.phase
        g = safe.green_elapsed_ms(now_ms)
        if g < MIN_GREEN_MS:
            return cur
        cap = MAX_GREEN_MS.get(self.rung, 30000)
        if any(self.tail_on[a] for a in PHASE_APPROACHES[cur]):
            cap += 10000                        # let a jam that reached the line drain
        if g >= cap:
            self.why = f"max green {cap // 1000} s"
            return other_phase(cur)
        p_cur = self._pressure(cur, blocked)
        p_oth = self._pressure(other_phase(cur), blocked)
        if p_cur < GAP_OUT_Q and p_oth >= SWITCH_MIN_Q:
            self.why = f"{cur} empty, {other_phase(cur)} waiting ({p_oth:.0f})"
            return other_phase(cur)
        if p_oth >= SWITCH_MIN_Q and p_oth > 1.4 * p_cur + 3:
            self.why = f"pressure {other_phase(cur)} {p_oth:.0f} > {cur} {p_cur:.0f}"
            return other_phase(cur)
        self.why = f"keep {cur} (pressure {p_cur:.0f} vs {p_oth:.0f})"
        return cur

    def _fixed_phase(self, now_ms: int, safe: SafeController) -> str:
        if safe.state == YELLOW:
            return safe.next_phase
        if safe.state in (ALLRED, FLASH):
            return safe.phase
        cur = safe.phase
        if safe.green_elapsed_ms(now_ms) >= FIXED_PLAN_MS[cur]:
            return other_phase(cur)
        return cur

    # -------------------------------------------------------------------- step
    def step(self, now_ms: int, pkg: Optional[dict], safe: SafeController,
             blocked: Optional[Dict[str, bool]] = None) -> Frame:
        blocked = blocked or {}
        max_green = HARD_MAX_MS
        if self.mode == "fixed":
            self.rung, self.rung_why = "C", "fixed-time baseline (no sensors used)"
        else:
            if pkg is None:
                pkg = {"readings": {a: {"cam": None, "radar": None} for a in APPROACHES},
                       "conf": {"cam": 0.0, "radar": 0.0}}
            self.q_est = self.fusion.update(pkg["readings"], pkg["conf"])
            self._update_rung(now_ms, pkg["conf"])
            self._update_tail(now_ms)

        desired: Optional[str] = None
        if self.override and now_ms < self.override[1]:
            desired = self.override[0]
            self.why = "manual override from control room"
        else:
            if self.override:
                self.override = None
                self._ev(now_ms, "manual override expired")
            if self.mode == "adaptive":
                desired = self._priority_phase(now_ms, safe)
                if desired is not None:
                    self.why = f"ambulance priority ({self.pr_state})"
        if desired is None:
            if self.rung == "C":
                desired = self._fixed_phase(now_ms, safe)
                self.why = "fixed-time plan"
                max_green = FIXED_PLAN_MS[desired] if self.rung_why.startswith("fixed") else FIXED_PLAN_MS[desired]
            else:
                desired = self._adaptive_phase(now_ms, safe, blocked)
                max_green = MAX_GREEN_MS[self.rung] + 10000

        self.seq += 1
        return Frame(self.seq, desired, MIN_GREEN_MS, max_green)

    # ------------------------------------------------------------------ status
    def status(self, now_ms: int) -> dict:
        eta = None
        if self.pr and self.jid in self.pr.eta_s and self.jid not in self.pr.passed:
            eta = round(max(0.0, self.pr.eta_s[self.jid] - (now_ms - self.pr_rx_ms) / 1000.0), 1)
        return {
            "rung": self.rung, "rung_why": self.rung_why, "why": self.why,
            "queue_est": {a: (None if v is None else round(v, 1)) for a, v in self.q_est.items()},
            "tail_on": dict(self.tail_on), "priority_state": self.pr_state, "eta_s": eta,
            "override": bool(self.override), "mode": self.mode,
        }
