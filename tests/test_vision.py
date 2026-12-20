import json
import os
import shutil
import subprocess
import sys

import pytest

from failsafe.app import App
from failsafe.contracts import VisionCount
from failsafe.security import make_headers
from vision.zone_counts import Zone, camera_health, count_zones, point_in_polygon, polygon_area

SQ = [(0, 0), (100, 0), (100, 100), (0, 100)]


def test_point_in_polygon_and_area():
    assert point_in_polygon((50, 50), SQ) and not point_in_polygon((150, 50), SQ)
    L = [(0, 0), (100, 0), (100, 40), (40, 40), (40, 100), (0, 100)]
    assert point_in_polygon((20, 80), L) and not point_in_polygon((80, 80), L)
    assert polygon_area(SQ) == 10000


def test_count_zones_uses_wheel_point_and_confidence():
    dets = [{"x1": 10, "y1": 10, "x2": 30, "y2": 40, "cls": "car", "conf": 0.9},
            {"x1": 60, "y1": 50, "x2": 80, "y2": 90, "cls": "two_wheeler", "conf": 0.7},
            {"x1": 300, "y1": 300, "x2": 340, "y2": 360, "cls": "car", "conf": 0.99},
            {"x1": 40, "y1": 90, "x2": 60, "y2": 130, "cls": "car", "conf": 0.9}]   # wheels at y=130, outside
    z = [Zone("J1", "W", SQ), Zone("J1", "E", [(200, 0), (300, 0), (300, 100), (200, 100)])]
    w, e = count_zones(dets, z, 1000)
    assert (w.count, e.count) == (2, 0)
    assert abs(w.confidence - 0.8) < 1e-9 and e.confidence == 0.8
    assert 0 < w.occupancy <= 1
    VisionCount.from_json(w.to_json())            # round-trips through the contract


def test_vision_contract_rejects_bad_values():
    with pytest.raises(ValueError):
        VisionCount.from_json('{"junction":"J1","approach":"Q","t_ms":0,"count":1,"occupancy":0.1,"confidence":0.5}')
    with pytest.raises(ValueError):
        VisionCount.from_json('{"junction":"J1","approach":"W","t_ms":0,"count":-1,"occupancy":0.1,"confidence":0.5}')


def test_camera_health_blind_dim_ok():
    np = pytest.importorskip("numpy")
    pytest.importorskip("cv2")
    rng = np.random.default_rng(0)
    black = np.zeros((240, 320), np.uint8)
    flat = np.full((240, 320), 128, np.uint8)                     # smeared lens: bright but no detail
    sharp = (rng.random((240, 320)) * 255).astype(np.uint8)
    dim = (rng.random((240, 320)) * 70).astype(np.uint8)
    assert camera_health(black) == 0.0 and camera_health(flat) == 0.0
    assert camera_health(sharp) == 0.9 and camera_health(dim) == 0.5


def test_signed_vision_feed_replaces_modelled_camera_for_that_approach():
    app = App(seed=2)
    app.sim.run(20)
    code, s = app.handle("POST", "/api/login", {}, b'{"driver_id":"CAM-J1","pin":"6612"}')
    assert code == 200

    def post(path, obj, sess):
        body = json.dumps(obj).encode()
        return app.handle("POST", path, make_headers(sess, "POST", path, body, clock=app.clock), body)

    vc = VisionCount("J1", "W", 0, 17, 0.5, 0.9)
    assert post("/api/vision", json.loads(vc.to_json()), s)[0] == 200
    true_q = app.sim.world.q["J1"]["W"]
    assert true_q < 12                                   # the modelled queue is small...
    for _ in range(6):                                   # ...but the detector says 25 vehicles
        post("/api/vision", {**json.loads(vc.to_json()), "count": 25}, s)
        app.sim.step()
    assert app.sim.ctrl["J1"].q_est["W"] > 14            # so the controller believes the detector
    # a camera device may not post for another junction, nor start trips
    vc2 = VisionCount("J2", "W", 0, 17, 0.5, 0.9)
    assert post("/api/vision", json.loads(vc2.to_json()), s)[0] == 403
    assert post("/api/request", {"etype": "Cardiac", "severity": 3, "source": "sim"}, s)[0] == 403
    # a driver may not post counts
    code, d = app.handle("POST", "/api/login", {}, b'{"driver_id":"AMB-101","pin":"4821"}')
    assert post("/api/vision", json.loads(vc.to_json()), d)[0] == 403
    # garbage is a 400, not a crash
    assert post("/api/vision", {"junction": "J1"}, s)[0] == 400


def test_extract_frames_script_on_a_synthetic_clip(tmp_path):
    cv2 = pytest.importorskip("cv2")
    np = pytest.importorskip("numpy")
    clip = str(tmp_path / "c.avi")
    vw = cv2.VideoWriter(clip, cv2.VideoWriter_fourcc(*"MJPG"), 10, (160, 120))
    if not vw.isOpened():
        pytest.skip("no video writer")
    for i in range(60):
        vw.write(np.full((120, 160, 3), i * 4 % 255, np.uint8))
    vw.release()
    root = os.path.join(os.path.dirname(__file__), "..")
    out = subprocess.run([sys.executable, os.path.join(root, "vision", "extract_frames.py"), clip, str(tmp_path / "f"), "--every", "2"],
                         capture_output=True, text=True)
    assert out.returncode == 0 and "wrote 3 frames" in out.stdout


def test_queued_field_in_contract_and_silent_feed_means_blind_camera():
    from failsafe.contracts import VisionCount
    ok = VisionCount.from_json('{"junction":"J1","approach":"W","t_ms":0,"count":5,"occupancy":0.2,"confidence":0.9,"queued":3}')
    assert ok.queued == 3
    assert VisionCount.from_json('{"junction":"J1","approach":"W","t_ms":0,"count":5,"occupancy":0.2,"confidence":0.9}').queued is None
    with pytest.raises(ValueError):
        VisionCount.from_json('{"junction":"J1","approach":"W","t_ms":0,"count":2,"occupancy":0.2,"confidence":0.9,"queued":3}')
    from failsafe.sim import Simulation
    s = Simulation(seed=3)
    s.run(10)
    rung = lambda: s.snapshot()["junctions"][0]["rung"]
    assert rung() == "A"
    # feed uses the QUEUED number and a weak confidence: the ladder drops to B
    for _ in range(4):
        s.inject_vision(VisionCount("J1", "W", 0, 9, 0.3, 0.5, 6))
        s.step()
    assert rung() == "B"
    assert s.ctrl["J1"].q_est["W"] is not None
    # the feed goes silent (blind frame / clip ended): camera counts as blind, never stays stale
    s.run(6)
    snap = s.snapshot()["junctions"][0]
    assert snap["rung"] == "B" and "camera weak" in snap["rung_why"]
    s.reset()
    assert not s.vision_seen
