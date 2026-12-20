"""Optional: mirror one junction's frames to the real STM32 over USB serial.

The Python SafeController keeps running as a SHADOW. The board's report line
("L,<seq>,<state>,<phase>,<NESW>") is compared with the shadow's, and the
dashboard shows whether they agree. That comparison is your hardware-in-the-
loop test.

NOT TESTED AGAINST REAL HARDWARE (no board here). Needs `pip install pyserial`.
Board side: parse "$F,seq,phase,min,max*XX\\n", run the same state machine as
safe_controller.py, drive the LEDs, answer with a report line each second.
"""
from __future__ import annotations

import threading
from typing import Dict, Optional


class SerialMirror:
    def __init__(self, port: str, junction: str = "J2", baud: int = 115200):
        import serial                       # imported late so the demo runs without it
        self.junction = junction
        self.port = port
        self.ser = serial.Serial(port, baud, timeout=0.2)
        self.last_report: Optional[str] = None
        self.frames_sent = 0
        self.reports = 0
        self._stop = threading.Event()
        threading.Thread(target=self._reader, daemon=True).start()

    def send(self, junction: str, data: bytes) -> None:
        if junction == self.junction:
            try:
                self.ser.write(data)
                self.frames_sent += 1
            except Exception:
                pass

    def _reader(self) -> None:
        buf = b""
        while not self._stop.is_set():
            try:
                buf += self.ser.read(64)
            except Exception:
                return
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                s = line.decode("ascii", "ignore").strip()
                if s.startswith("L,"):
                    self.last_report = s
                    self.reports += 1

    def status(self) -> Dict:
        return {"port": self.port, "junction": self.junction, "frames_sent": self.frames_sent,
                "reports": self.reports, "last_report": self.last_report}

    def close(self) -> None:
        self._stop.set()
        self.ser.close()
