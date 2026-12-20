#!/usr/bin/env python3
"""Start the FailSafe Signal demo.   python run_demo.py   (Python 3.9+, nothing to install)

  Control room : http://localhost:8000/
  Driver page  : http://<this laptop's IP>:8000/driver   (open on the phone, same Wi-Fi)

Options:
  --port 8000
  --seed 1            same seed = same traffic, so with/without-priority runs are comparable
  --serial COM5       mirror junction J2's frames to the STM32 (needs pyserial)
  --no-browser
"""
import argparse
import os
import sys
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from failsafe.app import App          # noqa: E402
from failsafe.server import lan_ip, serve   # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--serial", default=None, help="serial port of the STM32 board, e.g. COM5 or /dev/ttyACM0")
    ap.add_argument("--serial-junction", default="J2")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    app = App(seed=a.seed, audit_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "audit.log"))
    if a.serial:
        from failsafe.serial_link import SerialMirror
        app.hw = SerialMirror(a.serial, a.serial_junction)
        app.sim.mirror = app.hw.send
        print(f"mirroring {a.serial_junction} to {a.serial}")
    httpd, stop = serve(app, port=a.port)
    ip = lan_ip()
    print("\nFailSafe Signal demo running")
    print(f"  Control room : http://localhost:{a.port}/")
    print(f"  Driver page  : http://{ip}:{a.port}/driver   (phone on the same Wi-Fi)")
    print("  Demo logins  : AMB-101 / 4821   AMB-102 / 7345   VIP-001 / 9021")
    print("  Ctrl+C to stop\n")
    if not a.no_browser:
        try:
            webbrowser.open(f"http://localhost:{a.port}/")
        except Exception:
            pass
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        httpd.server_close()


if __name__ == "__main__":
    main()
