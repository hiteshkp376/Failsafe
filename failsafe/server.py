"""HTTP layer: stdlib only, so the demo runs with nothing to install.

  GET  /              control room dashboard
  GET  /driver        driver page (phone)
  GET  /api/state     snapshot (the pages poll this ~4 times a second)
  POST /api/login     driver id + PIN -> session key
  POST /api/request   signed: start an emergency trip
  POST /api/track     signed: GPS position (gps trips only)
  POST /api/cancel    signed
  POST /api/control   dashboard buttons (faults, override, speed, reset ...)
"""
from __future__ import annotations

import json
import mimetypes
import os
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .app import App
from .sim import DT_MS

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
PAGES = {"/": "index.html", "/driver": "driver.html"}
STATIC = {"/static/sha256.js", "/static/common.js", "/static/style.css"}
MAX_BODY = 16 * 1024


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "FailSafe/1.0"

        def log_message(self, *a):          # keep the console readable
            pass

        def _send(self, code: int, payload: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj).encode(), "application/json")

        def _file(self, rel: str) -> None:
            full = os.path.normpath(os.path.join(WEB_DIR, rel))
            if not full.startswith(os.path.normpath(WEB_DIR)) or not os.path.isfile(full):
                return self._json(404, {"error": "not found"})
            ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
            with open(full, "rb") as f:
                self._send(200, f.read(), ctype + ("; charset=utf-8" if ctype.startswith("text") or "javascript" in ctype else ""))

        def do_GET(self):
            path = self.path.split("?")[0]
            if path in PAGES:
                return self._file(PAGES[path])
            if path in STATIC:
                return self._file(path[len("/static/"):])
            code, obj = app.handle("GET", path, {}, b"")
            self._json(code, obj)

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                return self._json(413, {"error": "too large"})
            body = self.rfile.read(n) if n else b""
            hdrs = {k.lower(): v for k, v in self.headers.items()}
            code, obj = app.handle("POST", self.path.split("?")[0], hdrs, body)
            self._json(code, obj)

    return Handler


def sim_loop(app: App, stop: threading.Event) -> None:
    nxt = time.monotonic()
    while not stop.is_set():
        sp = app.speed
        if sp <= 0:
            time.sleep(0.05)
            nxt = time.monotonic()
            continue
        with app.lock:
            app.before_step()
            app.sim.step()
        nxt += (DT_MS / 1000.0) / sp
        delay = nxt - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            nxt = time.monotonic()


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def serve(app: App, host: str = "0.0.0.0", port: int = 8000):
    stop = threading.Event()
    threading.Thread(target=sim_loop, args=(app, stop), daemon=True).start()
    httpd = ThreadingHTTPServer((host, port), make_handler(app))
    httpd.daemon_threads = True
    return httpd, stop
