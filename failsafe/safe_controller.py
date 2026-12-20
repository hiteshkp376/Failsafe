"""Safe controller: the ONLY thing that touches the lamps.

This is the Python reference of what the STM32 firmware must do. The tests in
tests/test_safe_controller.py are the spec: port them to the board and run the
same fault injection.

Rules it enforces no matter what the controller sends:
  * never two conflicting greens (the lamp table is derived from one phase)
  * green is never shortened below min green
  * every change goes  GREEN -> YELLOW -> ALL-RED -> GREEN
  * a phase cannot be held past the hard maximum (no starvation)
  * no valid heartbeat for 2 s  -> FLASH (all-red flashing)
  * leaving FLASH needs 3 good heartbeats, then ALL-RED, then green
  * bad checksum, unknown phase or old sequence number -> frame ignored
"""
from __future__ import annotations

from typing import Dict, List, Optional

from .contracts import APPROACHES, PHASE_APPROACHES, PHASES, decode_frame, other_phase, Frame

GREEN, YELLOW, ALLRED, FLASH = "GREEN", "YELLOW", "ALLRED", "FLASH"


class SafeController:
    def __init__(self, min_green_ms: int = 8000, yellow_ms: int = 3000,
                 all_red_ms: int = 2000, hard_max_green_ms: int = 90000,
                 heartbeat_timeout_ms: int = 2000, resume_heartbeats: int = 3,
                 now_ms: int = 0):
        self.min_green_ms = min_green_ms
        self.yellow_ms = yellow_ms
        self.all_red_ms = all_red_ms
        self.hard_max_green_ms = hard_max_green_ms
        self.heartbeat_timeout_ms = heartbeat_timeout_ms
        self.resume_heartbeats = resume_heartbeats

        self.state = FLASH                 # power-up state is always FLASH
        self.since_ms = now_ms
        self.phase = "EW"                  # phase that is (or will be) green
        self.next_phase = "EW"
        self.last_hb_ms: Optional[int] = None
        self.last_seq = -1
        self.good_hb = 0

        self.req_phase = "EW"
        self.req_min_ms = min_green_ms
        self.req_max_ms = hard_max_green_ms

        self.faults: List[str] = []        # reasons frames were rejected / events
        self.flash_count = 0

    # ---------------------------------------------------------------- input
    def handle_bytes(self, now_ms: int, data: bytes) -> bool:
        f = decode_frame(data)
        if f is None:
            self._fault(now_ms, "bad_frame")
            return False
        return self.handle_frame(now_ms, f)

    def handle_frame(self, now_ms: int, f: Frame) -> bool:
        if f.phase not in PHASES:
            self._fault(now_ms, "bad_phase")
            return False
        if f.seq <= self.last_seq:
            self._fault(now_ms, "old_seq")
            return False
        self.last_seq = f.seq
        self.last_hb_ms = now_ms
        self.req_phase = f.phase
        self.req_min_ms = f.min_green_ms
        self.req_max_ms = f.max_green_ms
        if self.state == FLASH:
            self.good_hb += 1
        return True

    def _fault(self, now_ms: int, why: str) -> None:
        self.faults.append(f"{now_ms}:{why}")
        del self.faults[:-50]

    # ---------------------------------------------------------------- clock
    def tick(self, now_ms: int) -> None:
        elapsed = now_ms - self.since_ms

        if self.state != FLASH:
            silent = self.last_hb_ms is None or now_ms - self.last_hb_ms > self.heartbeat_timeout_ms
            if silent:
                self._enter(FLASH, now_ms)
                self.flash_count += 1
                self._fault(now_ms, "heartbeat_lost")
                return

        if self.state == FLASH:
            fresh = self.last_hb_ms is not None and now_ms - self.last_hb_ms <= self.heartbeat_timeout_ms
            if not fresh:
                self.good_hb = 0
            if self.good_hb >= self.resume_heartbeats and fresh:
                self.next_phase = self.req_phase
                self.phase = self.req_phase
                self._enter(ALLRED, now_ms)
        elif self.state == GREEN:
            min_g = max(self.min_green_ms, min(self.req_min_ms, self.hard_max_green_ms))
            max_g = min(self.hard_max_green_ms, max(self.req_max_ms, min_g))
            wants_change = self.req_phase != self.phase and elapsed >= min_g
            forced = elapsed >= max_g
            if wants_change or forced:
                self.next_phase = other_phase(self.phase)
                self._enter(YELLOW, now_ms)
        elif self.state == YELLOW:
            if elapsed >= self.yellow_ms:
                self.phase = self.next_phase
                self._enter(ALLRED, now_ms)
        elif self.state == ALLRED:
            if elapsed >= self.all_red_ms:
                self._enter(GREEN, now_ms)

    def _enter(self, state: str, now_ms: int) -> None:
        self.state = state
        self.since_ms = now_ms
        if state == FLASH:
            self.good_hb = 0

    # --------------------------------------------------------------- output
    def green_elapsed_ms(self, now_ms: int) -> int:
        return now_ms - self.since_ms if self.state == GREEN else 0

    def lamps(self) -> Dict[str, str]:
        """R / Y / G per approach, or F (flashing red) in FLASH."""
        if self.state == FLASH:
            return {a: "F" for a in APPROACHES}
        lamps = {a: "R" for a in APPROACHES}
        if self.state == GREEN:
            for a in PHASE_APPROACHES[self.phase]:
                lamps[a] = "G"
        elif self.state == YELLOW:
            for a in PHASE_APPROACHES[self.phase]:
                lamps[a] = "Y"
        return lamps

    def report(self) -> str:
        """What the STM32 sends back over UART: L,<seq>,<state>,<phase>,<N E S W>"""
        lp = self.lamps()
        return f"L,{self.last_seq},{self.state},{self.phase},{''.join(lp[a] for a in APPROACHES)}"
