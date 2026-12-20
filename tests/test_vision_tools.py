import json
import os

import pytest

from vision.classes import CLASSES
from vision.eval_counts import evaluate, read_labels
from vision.make_dataset import build, split_clip
from vision.prelabel import prelabel_dir, to_yolo_lines
from vision.zone_counts import Zone

np = pytest.importorskip("numpy")


class Img:                       # tiny stand-in for a cv2 image
    shape = (100, 200, 3)


def fake_read(path):
    return Img()


def test_class_map_covers_the_uvh26_names_and_only_valid_classes():
    cm = json.load(open(os.path.join(os.path.dirname(__file__), "..", "vision", "class_map.json")))
    names = ["Hatchback", "Sedan", "SUV", "MUV", "Bus", "Truck", "Three-wheeler", "Two-wheeler",
             "LCV", "Mini-bus", "Tempo-traveller", "Bicycle", "Van"]
    for n in names:
        assert n.lower() in cm, n
    assert all(v in CLASSES for k, v in cm.items() if not k.startswith("_"))


def test_to_yolo_lines_maps_filters_and_normalises():
    dets = [{"x1": 20, "y1": 10, "x2": 60, "y2": 50, "cls": "car", "conf": 0.9},
            {"x1": 0, "y1": 0, "x2": 10, "y2": 10, "cls": "other", "conf": 0.9},            # unmapped class
            {"x1": 5, "y1": 5, "x2": 50, "y2": 50, "cls": "car", "conf": 0.1},              # low confidence
            {"x1": 300, "y1": 20, "x2": 400, "y2": 60, "cls": "two_wheeler", "conf": 0.8}]  # outside image
    lines = to_yolo_lines(dets, 200, 100)
    assert lines == ["2 0.200000 0.300000 0.200000 0.400000"]


def test_prelabel_dir_writes_labels_and_classes(tmp_path):
    for n in ("f00000.jpg", "f00001.jpg"):
        (tmp_path / n).write_bytes(b"x")
    det = lambda img: [{"x1": 20, "y1": 10, "x2": 60, "y2": 50, "cls": "three_wheeler", "conf": 0.9}]
    assert prelabel_dir(str(tmp_path), det, fake_read) == 2
    assert (tmp_path / "f00000.txt").read_text().startswith("1 ")
    assert (tmp_path / "classes.txt").read_text().split() == CLASSES


def test_time_split_has_gap_and_no_overlap():
    names = [f"f{i:05d}.jpg" for i in range(40)]
    tr, va = split_clip(names, 0.25, 5)
    assert len(va) == 10 and va[0] == "f00030.jpg"
    assert tr[-1] == "f00024.jpg"                       # frames 25..29 discarded
    assert not set(tr) & set(va)


def test_build_dataset_and_yaml(tmp_path):
    for clip in ("A", "B"):
        d = tmp_path / clip
        d.mkdir()
        for i in range(20):
            (d / f"f{i:05d}.jpg").write_bytes(b"x")
            (d / f"f{i:05d}.txt").write_text("0 0.5 0.5 0.1 0.1\n")
    out = tmp_path / "data"
    c = build([str(tmp_path / "A"), str(tmp_path / "B")], str(out), 0.25, 3)
    assert c["val"] == 10 and c["train"] == 2 * (15 - 3)
    y = (out / "data.yaml").read_text()
    assert "0: two_wheeler" in y and "3: bus_truck" in y
    # whole-clip validation: train on A, validate on B
    out2 = tmp_path / "data2"
    c2 = build([str(tmp_path / "A"), str(tmp_path / "B")], str(out2), val_clips=["B"])
    assert c2 == {"train": 20, "val": 20}
    names_train = set(os.listdir(out2 / "images" / "train"))
    assert all(n.startswith("A_") for n in names_train)


def test_eval_counts_before_after(tmp_path):
    img_dir, lbl_dir = tmp_path / "img", tmp_path / "lbl"
    img_dir.mkdir(); lbl_dir.mkdir()
    for i in range(4):
        (img_dir / f"f{i}.jpg").write_bytes(b"x")
        # two vehicles in the zone (left half), wheels at y = 0.5*100 + 0.1*100/2 = 55
        (lbl_dir / f"f{i}.txt").write_text("2 0.25 0.5 0.1 0.1\n2 0.35 0.5 0.1 0.1\n")
    zone = Zone("J1", "W", [(0, 0), (100, 0), (100, 100), (0, 100)])
    truth_like = lambda img: [{"x1": 40, "y1": 45, "x2": 60, "y2": 55, "cls": "car", "conf": 1},
                              {"x1": 60, "y1": 45, "x2": 80, "y2": 55, "cls": "car", "conf": 1}]
    misses = lambda img: truth_like(img)[:1]                       # misses one vehicle every frame
    good = evaluate(str(img_dir), str(lbl_dir), [zone], truth_like, fake_read)["ALL"]
    bad = evaluate(str(img_dir), str(lbl_dir), [zone], misses, fake_read)["ALL"]
    assert good["mae"] == 0 and good["within_1_pct"] == 100
    assert bad["mae"] == 1 and bad["bias"] == -1 and bad["frames"] == 4
    assert read_labels(str(lbl_dir / "f0.txt"), 200, 100)[0]["cls"] == "car"
