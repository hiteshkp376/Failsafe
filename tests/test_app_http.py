import json
import threading
import urllib.error
import urllib.request

from failsafe.app import App
from failsafe.security import make_headers
from failsafe.server import make_handler
from http.server import ThreadingHTTPServer


def call(app, path, obj, session=None, method="POST", **kw):
    body = json.dumps(obj).encode()
    h = make_headers(session, method, path, body, clock=app.clock, **kw) if session else {}
    return app.handle(method, path, h, body)


def login(app, who="AMB-101", pin="4821"):
    code, s = app.handle("POST", "/api/login", {}, json.dumps({"driver_id": who, "pin": pin}).encode())
    assert code == 200 and "server_time" in s
    return s


def test_login_bad_pin():
    app = App()
    code, _ = app.handle("POST", "/api/login", {}, b'{"driver_id":"AMB-101","pin":"1"}')
    assert code == 401


def test_signed_gps_trip_end_to_end_through_app():
    app = App(seed=3)
    app.sim.run(60)
    s = login(app)
    code, r = call(app, "/api/request", {"etype": "Cardiac", "severity": 3, "source": "gps"}, s)
    assert code == 200 and r["route"] == ["J1", "J2", "J3"]
    # a second request while a trip runs is refused
    assert call(app, "/api/request", {"etype": "Cardiac", "severity": 3, "source": "gps"}, s)[0] == 409
    # drive east along the demo road using real lat/lon
    from failsafe import geo
    for x in list(range(-250, 1050, 20)) + [1060]:
        lat, lon = geo.xy_to_latlon(x)
        code, r = call(app, "/api/track", {"lat": lat, "lon": lon, "speed_mps": 10}, s)
        assert code == 200, r
        app.sim.run(1)
    app.sim.run(3)
    assert app.sim.trips and app.sim.trips[-1]["source"] == "gps"


def test_track_rejects_off_route_nan_and_wrong_trip_type():
    app = App()
    s = login(app)
    assert call(app, "/api/track", {"lat": 13.0, "lon": 80.2}, s)[0] == 409           # no trip yet
    call(app, "/api/request", {"etype": "Burns", "severity": 2, "source": "gps"}, s)
    assert call(app, "/api/track", {"lat": 13.01, "lon": 80.2}, s)[1]["error"] == "off_route"
    assert call(app, "/api/track", {"lat": float("nan"), "lon": 80.2}, s)[0] == 400
    assert call(app, "/api/track", {"lat": 13.0, "lon": 80.2, "speed_mps": 900}, s)[0] == 400
    assert call(app, "/api/track", {"lon": 80.2}, s)[0] == 400


def test_anchor_maps_phone_position_to_route_start():
    app = App()
    s = login(app)
    call(app, "/api/request", {"etype": "Burns", "severity": 2, "source": "gps"}, s)
    code, r = call(app, "/api/track", {"lat": 12.5, "lon": 77.5, "speed_mps": 0, "anchor": True}, s)
    assert code == 200 and r["x"] == -250.0
    code, r = call(app, "/api/track", {"lat": 12.5, "lon": 77.5 + 100 / (111320 * 0.9763), "speed_mps": 5}, s)
    assert code == 200 and abs(r["x"] - (-150.0)) < 2


def test_bad_inputs_are_400_not_crashes():
    app = App()
    s = login(app)
    assert call(app, "/api/request", {"etype": "Dance", "severity": 3}, s)[0] == 400
    assert call(app, "/api/request", {"etype": "Cardiac", "severity": "x"}, s)[0] == 400
    assert call(app, "/api/request", {"etype": "Cardiac", "severity": 7}, s)[0] == 409
    assert app.handle("POST", "/api/control", {}, b"not json")[0] == 400
    assert app.handle("POST", "/api/control", {}, b'{"action":"nope"}')[0] == 400
    assert app.handle("POST", "/api/control", {}, b'{"action":"fault","kind":"x","value":"y"}')[0] == 400
    assert app.handle("POST", "/api/control", {}, b'{"action":"speed","value":1e9}')[0] == 400
    assert app.handle("GET", "/api/nothing", {}, b"")[0] == 404


def test_attack_buttons_are_all_rejected_with_the_right_reason():
    app = App()
    want = {"unsigned": "missing_headers", "forged": "bad_signature", "tampered": "bad_signature",
            "stale": "stale_timestamp", "replay": "replayed_nonce"}
    for kind, reason in want.items():
        code, r = app.handle("POST", "/api/control", {}, json.dumps({"action": "attack", "kind": kind}).encode())
        assert code == 200 and r["status"] == 401 and r["result"]["error"] == reason, (kind, r)
    assert sum(1 for e in app.sec.audit_log if e["result"] == "REJECTED") >= 5


def test_demo_trip_button_uses_the_signed_path_and_shows_in_audit():
    app = App()
    code, r = app.handle("POST", "/api/control", {}, b'{"action":"demo_trip","severity":3,"etype":"Stroke"}')
    assert code == 200 and r["ok"]
    assert any(e["action"] == "/api/request" and e["result"] == "ACCEPTED" for e in app.sec.audit_log)
    assert app.sim.trip["etype"] == "Stroke"


def test_real_http_server_serves_pages_and_state():
    app = App()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(app))
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        base = f"http://127.0.0.1:{port}"
        for path, needle in (("/", "control room"), ("/driver", "driver"), ("/static/sha256.js", "FSCrypto"),
                             ("/static/common.js", "FS ="), ("/static/style.css", "--bg")):
            data = urllib.request.urlopen(base + path).read().decode()
            assert needle in data, path
        st = json.loads(urllib.request.urlopen(base + "/api/state").read())
        assert [j["id"] for j in st["junctions"]] == ["J1", "J2", "J3"]
        # path traversal does not leak files
        for bad in ("/static/../failsafe/app.py", "/static/%2e%2e/failsafe/app.py", "/../run_demo.py"):
            try:
                urllib.request.urlopen(base + bad)
                raise AssertionError("served " + bad)
            except urllib.error.HTTPError as e:
                assert e.code == 404
        # full signed flow over real HTTP
        req = urllib.request.Request(base + "/api/login", data=b'{"driver_id":"AMB-101","pin":"4821"}', method="POST")
        s = json.loads(urllib.request.urlopen(req).read())
        body = json.dumps({"etype": "Cardiac", "severity": 2, "source": "sim"}).encode()
        h = make_headers(s, "POST", "/api/request", body)
        req = urllib.request.Request(base + "/api/request", data=body, method="POST",
                                     headers={"Content-Type": "application/json", **{k.title() if False else k: v for k, v in h.items()}})
        assert json.loads(urllib.request.urlopen(req).read())["ok"]
        try:                                   # same bytes again = replay
            urllib.request.urlopen(req)
            raise AssertionError("replay accepted")
        except urllib.error.HTTPError as e:
            assert e.code == 401 and json.loads(e.read())["error"] in ("replayed_nonce",)
        # oversized body refused
        big = urllib.request.Request(base + "/api/control", data=b"x" * 40000, method="POST")
        try:
            urllib.request.urlopen(big)
            raise AssertionError("accepted 40 kB")
        except urllib.error.HTTPError as e:
            assert e.code == 413
    finally:
        httpd.shutdown()
