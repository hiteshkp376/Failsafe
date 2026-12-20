import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from vision.augment_weather import add_haze, add_lowlight, add_rain, degrade
from vision.dehaze import Dehazer, dehaze_dcp, haze_score
from vision.pipeline import HAZE_CONF_CAP, VisionPipeline
from vision.tracker import IoUTracker, LineCounter, iou, zone_stats
from vision.zone_counts import Zone


def det(x, y, w=40, h=60, cls="car", conf=0.9):
    return {"x1": x, "y1": y, "x2": x + w, "y2": y + h, "cls": cls, "conf": conf}


# ------------------------------------------------------------------ tracker
def test_iou_basic():
    assert iou([0, 0, 10, 10], [0, 0, 10, 10]) == 1.0
    assert iou([0, 0, 10, 10], [20, 20, 30, 30]) == 0.0
    assert abs(iou([0, 0, 10, 10], [5, 0, 15, 10]) - 1 / 3) < 1e-9


def test_ids_persist_and_two_vehicles_do_not_swap():
    tr = IoUTracker()
    ids = {}
    for k in range(30):
        t = k * 0.2
        out = tr.update([det(10 + 12 * k, 100), det(600 - 12 * k, 200, cls="two_wheeler")], t)
        if k >= 3:
            assert len(out) == 2
            for o in out:
                ids.setdefault(o.cls, o.id)
                assert ids[o.cls] == o.id          # same id the whole way, even as they cross x-ranges
    assert len(set(ids.values())) == 2


def test_survives_missed_detections_and_is_counted_while_coasting():
    tr = IoUTracker()
    for k in range(8):
        tr.update([det(100 + 5 * k, 100)], k * 0.2)
    tid = tr.tracks[0].id
    for k in range(8, 10):                      # detector flickers off for two frames
        tr.update([], k * 0.2)
    z = Zone("J1", "W", [(0, 0), (1000, 0), (1000, 400), (0, 400)])
    assert zone_stats(tr, [z], 2.0)[("J1", "W")]["count"] == 1      # still counted
    tr.update([det(100 + 5 * 10, 100)], 2.0)
    assert tr.tracks[0].id == tid


def test_track_dies_after_max_missed():
    tr = IoUTracker(max_missed=4)
    for k in range(5):
        tr.update([det(100, 100)], k * 0.2)
    for k in range(5, 12):
        tr.update([], k * 0.2)
    assert tr.tracks == []


def test_stopped_vs_moving_vs_new():
    tr = IoUTracker()
    for k in range(25):
        t = k * 0.2
        tr.update([det(300, 100), det(10 + 20 * k, 250)], t)
    now = 24 * 0.2
    by_y = {t.box[1]: t for t in tr.tracks}
    assert tr.is_stopped(by_y[100], now) and not tr.is_stopped(by_y[250], now)
    # a track younger than the window is never called stopped
    tr2 = IoUTracker()
    for k in range(4):
        tr2.update([det(300, 100)], k * 0.2)
    assert not tr2.is_stopped(tr2.tracks[0], 0.6)


def test_zone_stats_queued_counts_only_stopped_vehicles():
    tr = IoUTracker()
    z = Zone("J1", "W", [(0, 0), (700, 0), (700, 400), (0, 400)])
    for k in range(25):
        tr.update([det(300, 100), det(350, 120), det(10 + 20 * k, 250)], k * 0.2)
    st = zone_stats(tr, [z], 24 * 0.2)[("J1", "W")]
    assert st["count"] == 3 and st["queued"] == 2


def test_line_counter_counts_each_crossing_once():
    tr = IoUTracker()
    lc = LineCounter((500, 0), (500, 400))
    for k in range(40):
        lc.update(tr.update([det(20 + 18 * k, 100)], k * 0.2))
    assert (lc.n_in, lc.n_out) == (1, 0) or (lc.n_in, lc.n_out) == (0, 1)
    assert lc.n_in + lc.n_out == 1


# ------------------------------------------------------------------- dehaze
def scene(h=240, w=320, seed=0):
    """Colourful road-like test scene with real dark areas (the prior needs them)."""
    rng = np.random.default_rng(seed)
    img = np.zeros((h, w, 3), np.uint8)
    img[: h // 3] = (160, 120, 60)                                   # sky-ish
    img[h // 3:] = (60, 60, 60)                                      # road
    for _ in range(40):
        x, y = int(rng.integers(0, w - 30)), int(rng.integers(h // 3, h - 20))
        c = tuple(int(v) for v in rng.choice([0, 40, 200, 255], 3))
        cv2.rectangle(img, (x, y), (x + int(rng.integers(10, 30)), y + int(rng.integers(8, 20))), c, -1)
    return img


def test_dehaze_moves_a_hazy_image_back_toward_the_clear_one():
    clear = scene()
    hazy = add_haze(clear, 1.0)
    out = dehaze_dcp(hazy)
    err_hazy = np.abs(hazy.astype(float) - clear).mean()
    err_out = np.abs(out.astype(float) - clear).mean()
    assert err_out < 0.7 * err_hazy, (err_hazy, err_out)


def test_haze_score_orders_clear_hazy_and_dark():
    clear = scene()
    s_clear, s_hazy = haze_score(clear), haze_score(add_haze(clear, 1.0))
    s_dark = haze_score(add_lowlight(clear, 1.5))
    assert s_hazy > 0.30 > s_clear
    assert s_dark < 0.30


def test_auto_mode_leaves_clear_frames_untouched_and_treats_hazy_ones():
    clear = scene()
    d = Dehazer("auto")
    out, applied, _ = d.process(clear)
    assert not applied and out is clear
    out, applied, _ = d.process(add_haze(clear, 1.0))
    assert applied
    with pytest.raises(ValueError):
        Dehazer("sometimes")
    assert Dehazer("off").process(add_haze(clear, 1.0))[1] is False
    assert Dehazer("on").process(clear)[1] is True


def test_weather_degradations_change_the_image_in_the_expected_direction():
    clear = scene()
    assert add_haze(clear, 1.0).std() < clear.std()                 # less contrast
    assert add_lowlight(clear, 1.0).mean() < 0.5 * clear.mean()     # darker
    assert add_rain(clear, 1.0).shape == clear.shape and not np.array_equal(add_rain(clear, 1.0), clear)
    assert degrade(clear, "none") is clear
    with pytest.raises(ValueError):
        degrade(clear, "snow")


# ----------------------------------------------------------------- pipeline
def test_pipeline_counts_queued_and_caps_confidence_in_haze():
    z = Zone("J1", "W", [(0, 0), (320, 0), (320, 240), (0, 240)])
    fake = lambda img: [det(100, 100, 30, 40), det(160, 110, 30, 40), det(10 + 10 * pipe.k, 160, 30, 40)]
    pipe = VisionPipeline(fake, [z], "auto")
    pipe.k = 0
    clear = scene()
    for k in range(30):
        pipe.k = k
        pipe.process(clear, k * 0.2)
    msgs = pipe.messages(6000)
    assert len(msgs) == 1 and msgs[0].count == 3 and msgs[0].queued == 2
    assert msgs[0].confidence == 0.9 and not pipe.last["dehazed"]
    pipe.k = 30
    pipe.process(add_haze(clear, 1.0), 6.2)
    assert pipe.last["dehazed"] and pipe.last["health"] <= HAZE_CONF_CAP
    assert pipe.messages(6200)[0].confidence <= HAZE_CONF_CAP


def test_pipeline_blind_frame_sends_nothing_and_skips_detector():
    called = []
    z = Zone("J1", "W", [(0, 0), (320, 0), (320, 240), (0, 240)])
    pipe = VisionPipeline(lambda img: called.append(1) or [], [z], "off")
    pipe.process(np.zeros((240, 320, 3), np.uint8), 0.0)
    assert pipe.messages(0) == [] and called == []
