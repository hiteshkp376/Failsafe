"""FailSafe Signal - vision master script (TECH BALLERS).

Pretrained COCO YOLO11s (Ultralytics)  +  our fine-tune on our own clip  +  weather robustness  +  dehazing.

Why not IISc UVH-26: the downloaded UVH-26 YOLOv11-S file (an epoch-4 checkpoint) holds 584 infinite
batch-norm variances in 20 layers. Under AMP on a T4 this gave NaN loss from epoch 1; in full precision it trained
but scored mAP50 = 0, because the infinite values switch those layers off. Every weights file is now checked.
Run the steps in order on Google Colab (GPU: T4). Each step is a sub-command.

  1. weights   download COCO YOLO11s (yolo11s.pt), check it has no NaN/Inf, save as weights/base.pt
  2. names     print the model's class names and write class_map.json (CHECK IT by eye)
  3. extract   frames from clip A (train) and clip B (test), 1 frame every 2 s
  4. prelabel  the pretrained model draws boxes on every frame -> you CORRECT them (Roboflow/CVAT/LabelImg)
  5. build     dataset: clip A -> train/val (split by time) + mist/rain/low-light copies; clip B kept apart
  6. train     fine-tune from the base (imgsz 960, 40 epochs, freeze 10, AdamW lr 0.001, fixed seed, full precision)
  7. eval      BEFORE (pretrained) vs AFTER (ours) on clip B: clear, mist light/medium/heavy, rain, low light,
               each with no enhancement / DCP dehaze / CLAHE / AUTO. mAP50 + count error, plus sparse / medium /
               dense traffic scored separately. Writes the tables.

Folder layout (pass --root, e.g. /content/drive/MyDrive/FailSafe):
  clips/clipA.mp4 clips/clipB.mp4      your recordings (A trains, B tests; never mix them)
  frames/A/*.jpg frames/B/*.jpg         made by `extract` (name = clip + time in ms, used for the time split)
  labels/A/*.txt labels/B/*.txt         YOLO txt, 4 classes, made by `prelabel`, corrected by you
  labels_pre/A labels_pre/B             untouched copy of the pre-labels (used to check you corrected them)
  weights/base.pt                       made by `weights`
  data/                                 made by `build` (and the eval image sets)
  runs/                                 training output
  results/                              eval tables

Classes (fixed 4-class map, the same for train and test): two_wheeler, auto, car, heavy.

Honest limits (say them in the pitch):
- Mist, rain and low light here are SYNTHETIC (physics-style model on our frames). They show robustness to
  that model, not to real fog. Real misty footage, if you get any, is the real test.
- Count error here is per whole frame, not per zone. Zone counts come from the run-time pipeline.
- Credit Ultralytics / COCO for the base model. We claim the fine-tune, the weather work, the dehaze decision
  and the numbers.
- Stopped vs moving vehicles: the detector finds a vehicle in each frame whether it moves or not (if stopped
  vehicles are boxed in the labels). Deciding that a vehicle is STOPPED (queued) is the tracker's job at run time.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import shutil
import sys
import time
import zlib
from pathlib import Path

import cv2
import numpy as np

CLASSES = ["two_wheeler", "auto", "car", "heavy"]
# keyword -> class index. Checked in this order. Used only to PROPOSE class_map.json; you confirm it.
# Whole-word matches on the normalised name (lower case, punctuation -> space).
MAP_RULES = [
    (("two wheeler", "twowheeler", "motorcycle", "motorbike", "scooter", "bicycle", "bike"), 0),
    (("three wheeler", "threewheeler", "auto", "autorickshaw", "rickshaw"), 1),
    (("bus", "minibus", "truck", "lcv", "tempo", "lorry", "hcv", "tractor", "trailer"), 3),
    (("hatchback", "sedan", "suv", "muv", "van", "car", "jeep"), 2),
]
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
SEED = 0


def stable_seed(*parts) -> int:
    """Same number every run (Python's hash() changes between runs)."""
    return zlib.crc32("|".join(map(str, parts)).encode()) & 0x7FFFFFFF


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def images_in(d: Path):
    return sorted(p for p in Path(d).glob("*") if p.suffix.lower() in IMG_EXT)


# =====================================================================
# Weather (synthetic) - atmospheric scattering model I = J*t + A*(1-t)
# =====================================================================
HAZE_LEVELS = {"light": (0.8, 1.2), "medium": (1.6, 2.2), "heavy": (2.6, 3.4)}


def _depth(h, w, rng, horizon=0.35):
    """Relative depth for a raised camera looking down a road: higher in the image = farther."""
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    d = np.repeat(np.clip(1 - (ys - horizon) / (1 - horizon), 0.05, 1.0), w, axis=1)
    small = rng.random((max(h // 64, 2), max(w // 64, 2))).astype(np.float32)
    return np.clip(d * (0.8 + 0.4 * cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)), 0.02, 1.2)


def add_haze(img, beta, airlight=0.85, rng=None):
    rng = rng or np.random.default_rng()
    t = np.exp(-beta * _depth(*img.shape[:2], rng))[..., None].astype(np.float32)
    out = img.astype(np.float32) * t + np.float32(airlight * 255) * (1 - t)
    return np.clip(out, 0, 255).astype(np.uint8)


def add_rain(img, rng=None, density=0.0006, length=18, slant=0.25):
    rng = rng or np.random.default_rng()
    h, w = img.shape[:2]
    layer = np.zeros((h, w), np.uint8)
    n = int(density * h * w)
    for x, y, l in zip(rng.integers(0, w, n), rng.integers(0, h, n), rng.integers(length // 2, length + 1, n)):
        cv2.line(layer, (int(x), int(y)), (int(x + slant * l), int(y + l)), 210, 1, cv2.LINE_AA)
    out = cv2.addWeighted(img, 1.0, cv2.cvtColor(cv2.GaussianBlur(layer, (3, 3), 0), cv2.COLOR_GRAY2BGR), 0.45, 0)
    return cv2.addWeighted(out, 0.9, np.full_like(out, 150), 0.1, 0)


def add_lowlight(img, gain=0.35, noise=6.0, rng=None):
    rng = rng or np.random.default_rng()
    lut = np.clip(((np.arange(256) / 255.0) ** 1.6) * gain * 255, 0, 255).astype(np.uint8)
    out = cv2.LUT(img, lut).astype(np.int16) + rng.normal(0, noise, img.shape).astype(np.int16)
    return np.clip(out, 0, 255).astype(np.uint8)


def random_weather(img, rng):
    kind = ["haze", "haze", "rain", "lowlight", "haze_rain"][int(rng.integers(5))]  # mist weighted x2
    if kind == "haze":
        return add_haze(img, float(rng.uniform(0.8, 3.4)), float(rng.uniform(0.75, 0.95)), rng), kind
    if kind == "rain":
        return add_rain(img, rng, float(rng.uniform(0.0003, 0.001))), kind
    if kind == "lowlight":
        return add_lowlight(img, float(rng.uniform(0.2, 0.5)), rng=rng), kind
    h = add_haze(img, float(rng.uniform(0.8, 2.0)), float(rng.uniform(0.75, 0.9)), rng)
    return add_rain(h, rng, float(rng.uniform(0.0003, 0.0007))), kind


# Fixed test conditions (deterministic per image, so BEFORE and AFTER see identical pixels)
def make_condition(img, cond, seed):
    rng = np.random.default_rng(seed)
    if cond == "clear":
        return img
    if cond.startswith("mist_"):
        lo, hi = HAZE_LEVELS[cond[5:]]
        return add_haze(img, float(rng.uniform(lo, hi)), 0.85, rng)
    if cond == "rain":
        return add_rain(img, rng, 0.0007)
    if cond == "lowlight":
        return add_lowlight(img, 0.3, rng=rng)
    raise ValueError(cond)


CONDITIONS = ["clear", "mist_light", "mist_medium", "mist_heavy", "rain", "lowlight"]


# =====================================================================
# Enhancement: DCP dehazing, CLAHE, and AUTO (choose per frame)
# =====================================================================
def _dark(img, size):
    return cv2.erode(img.min(axis=2), cv2.getStructuringElement(cv2.MORPH_RECT, (size, size)))


def _guided(g, p, r, eps):
    k = (2 * r + 1, 2 * r + 1)
    m = lambda x: cv2.boxFilter(x, -1, k)
    mi, mp = m(g), m(p)
    a = (m(g * p) - mi * mp) / (m(g * g) - mi * mi + eps)
    return m(a) * g + m(mp - a * mi)


def dehaze_dcp(bgr, omega=0.9, t0=0.2, patch=15, work_width=960):
    """Dark channel prior (He et al. 2009). Classical, no weights."""
    h, w = bgr.shape[:2]
    s = min(1.0, work_width / w)
    small = cv2.resize(bgr, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA) if s < 1 else bgr
    im = small.astype(np.float32) / 255
    dark = _dark(im, patch)
    n = max(int(dark.size * 0.001), 1)
    A = np.clip(im.reshape(-1, 3)[np.argpartition(dark.ravel(), -n)[-n:]].mean(0), 0.5, 0.98)
    t = 1 - omega * _dark(im / A, patch)
    t = np.clip(_guided(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255, t, 30, 1e-3), t0, 1)
    if s < 1:
        t = cv2.resize(t, (w, h), interpolation=cv2.INTER_LINEAR)
    J = (bgr.astype(np.float32) / 255 - A) / t[..., None] + A
    return np.clip(J * 255, 0, 255).astype(np.uint8)


_CLAHE = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))


def enhance_clahe(bgr):
    """Contrast boost on the lightness channel; mainly for dusk / low light."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    lab[..., 0] = _CLAHE.apply(lab[..., 0])
    return cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)


def haze_score(bgr):
    """0..1, higher = hazier. Median dark channel at small size (haze lifts the darkest pixels)."""
    small = cv2.resize(bgr, (320, int(320 * bgr.shape[0] / bgr.shape[1])), interpolation=cv2.INTER_AREA)
    return float(np.median(_dark(small.astype(np.float32) / 255, 7)))


def brightness(bgr):
    return float(cv2.cvtColor(cv2.resize(bgr, (320, 180)), cv2.COLOR_BGR2GRAY).mean())


def enhance(bgr, mode, haze_thresh=0.30, dark_thresh=60.0):
    """Modes: none | dcp | clahe | auto. Returns (image, what_was_applied)."""
    if mode == "none":
        return bgr, "none"
    if mode == "dcp":
        return dehaze_dcp(bgr), "dcp"
    if mode == "clahe":
        return enhance_clahe(bgr), "clahe"
    if mode == "auto":
        if haze_score(bgr) >= haze_thresh:
            return dehaze_dcp(bgr), "dcp"
        if brightness(bgr) < dark_thresh:
            return enhance_clahe(bgr), "clahe"
        return bgr, "none"
    raise ValueError(mode)


MODES = ["none", "dcp", "clahe", "auto"]


# =====================================================================
# Class mapping
# =====================================================================
def propose_class_map(names: dict) -> dict:
    out = {}
    for i, n in names.items():
        norm = " " + re.sub(r"[^a-z0-9]+", " ", str(n).lower()).strip() + " "
        out[str(n)] = next((CLASSES[c] for keys, c in MAP_RULES if any(f" {k} " in norm for k in keys)), None)
    return out


def load_class_map(root: Path, names: dict) -> dict:
    """model class index -> our class index (or None = ignore)."""
    if [str(names[i]) for i in sorted(names)] == CLASSES:
        return {i: i for i in names}  # already our 4 classes (our fine-tuned model)
    p = root / "class_map.json"
    if not p.exists():
        raise SystemExit(f"{p} missing. Run the `names` step first and check it.")
    cmap = json.loads(p.read_text())
    out, missing = {}, []
    for i, n in names.items():
        if str(n) not in cmap:
            missing.append(n)
            out[i] = None
        else:
            v = cmap[str(n)]
            out[i] = CLASSES.index(v) if v else None
    if all(v is None for v in out.values()):
        raise SystemExit("class_map.json does not match this model's class names (it was made for another model). "
                         "Run:  names --overwrite  and check it.")
    if len(missing) == len(names):
        log("WARNING: none of the model's classes are in class_map.json")
    return out


def assert_finite(model, label="model"):
    """Stop if the weights hold NaN/Inf (what broke UVH-26). Checks weights AND batch-norm statistics."""
    import torch
    bad = [(k, int((~torch.isfinite(t.float())).sum())) for k, t in model.model.state_dict().items()
           if t.is_floating_point() and not torch.isfinite(t.float()).all()]
    if bad:
        raise SystemExit(f"{label}: {sum(n for _, n in bad)} NaN/Inf values in {len(bad)} tensors, e.g. {bad[:3]}. "
                         "This file cannot be trained or trusted. Use another weights file (default: yolo11s.pt).")


def label_check(root: Path, tag: str, stems) -> str:
    """How many label files are still exactly the model's pre-labels (i.e. not corrected)."""
    pre = root / "labels_pre" / tag
    if not pre.exists():
        return f"clip {tag}: no labels_pre/{tag} backup, so I cannot check whether the labels were corrected."
    same = total = 0
    for s in stems:
        p, l = pre / f"{s}.txt", root / "labels" / tag / f"{s}.txt"
        if p.exists() and l.exists():
            total += 1
            same += p.read_text().split() == l.read_text().split()
    msg = f"clip {tag}: {same} of {total} label files are unchanged from the pre-labels"
    if total and same / total > 0.5:
        msg = ("WARNING: " + msg + ". They look UNCORRECTED: scores are then measured against the model's own "
               "guesses and mean little. Correct them first.")
    return msg


# =====================================================================
# Steps
# =====================================================================
def step_weights(a):
    from ultralytics import YOLO
    m = YOLO(a.model)  # downloads yolo11s.pt from Ultralytics if needed
    assert_finite(m, a.model)
    src = Path(getattr(m, "ckpt_path", None) or a.model)
    out = a.root / "weights" / "base.pt"
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, out)
    log(f"saved {out} (from {a.model}; checked: no NaN/Inf). Classes: {m.names}")


def step_names(a):
    from ultralytics import YOLO
    m = YOLO(str(a.weights))
    assert_finite(m, str(a.weights))
    names = m.names
    print("model.names:", names)
    p = a.root / "class_map.json"
    cmap = propose_class_map(names)
    if p.exists() and not a.overwrite:
        log(f"{p} exists, not overwritten (use --overwrite). Proposed map was: {cmap}")
        return
    p.write_text(json.dumps(cmap, indent=2))
    log(f"wrote {p}. OPEN IT AND CHECK every line. null = ignored class.")
    for k, v in cmap.items():
        print(f"   {k:20s} -> {v}")


def step_extract(a):
    for clip_path, tag in ((a.clip_a, "A"), (a.clip_b, "B")):
        if clip_path is None:
            continue
        cap = cv2.VideoCapture(str(clip_path))
        if not cap.isOpened():
            raise SystemExit(f"cannot open {clip_path}")
        fps = cap.get(cv2.CAP_PROP_FPS) or 25
        out = a.root / "frames" / tag
        out.mkdir(parents=True, exist_ok=True)
        step, i, n = max(int(round(fps * a.every)), 1), 0, 0
        while True:
            ok = cap.grab()
            if not ok:
                break
            if i % step == 0:
                ok, f = cap.retrieve()
                if ok:
                    cv2.imwrite(str(out / f"{tag}_{int(i / fps * 1000):09d}.jpg"), f, [cv2.IMWRITE_JPEG_QUALITY, 95])
                    n += 1
            i += 1
        log(f"clip {tag}: {n} frames -> {out}")


def _predict(model, paths, imgsz, conf, batch=8):
    """Yields (path, [(model_cls, conf, x1, y1, x2, y2), ...])."""
    for k in range(0, len(paths), batch):
        chunk = [str(p) for p in paths[k:k + batch]]
        for p, r in zip(chunk, model.predict(chunk, imgsz=imgsz, conf=conf, iou=0.6, max_det=300, verbose=False)):
            b = r.boxes
            dets = [] if b is None else [(int(c), float(s), *map(float, xy))
                                         for c, s, xy in zip(b.cls.tolist(), b.conf.tolist(), b.xyxy.tolist())]
            yield Path(p), dets, r.orig_shape


def step_prelabel(a):
    from ultralytics import YOLO
    model = YOLO(str(a.weights))
    assert_finite(model, str(a.weights))
    cmap = load_class_map(a.root, model.names)
    for tag in a.clips:
        imgs = images_in(a.root / "frames" / tag)
        out = a.root / "labels" / tag
        out.mkdir(parents=True, exist_ok=True)
        (out / "classes.txt").write_text("\n".join(CLASSES) + "\n")
        todo = [p for p in imgs if a.overwrite or not (out / (p.stem + ".txt")).exists()]
        n_box = 0
        for p, dets, (h, w) in _predict(model, todo, a.imgsz, a.conf):
            lines = []
            for c, s, x1, y1, x2, y2 in dets:
                k = cmap.get(c)
                if k is None:
                    continue
                lines.append(f"{k} {(x1 + x2) / 2 / w:.6f} {(y1 + y2) / 2 / h:.6f} {(x2 - x1) / w:.6f} {(y2 - y1) / h:.6f}")
            text = "\n".join(lines) + ("\n" if lines else "")
            (out / (p.stem + ".txt")).write_text(text)
            pre = a.root / "labels_pre" / tag  # untouched copy, to check later that you corrected them
            pre.mkdir(parents=True, exist_ok=True)
            (pre / (p.stem + ".txt")).write_text(text)
            n_box += len(lines)
        log(f"clip {tag}: pre-labelled {len(todo)} frames ({n_box} boxes) -> {out}. NOW CORRECT THEM.")


def read_labels(txt: Path):
    if not txt.exists():
        return None
    rows = []
    for line in txt.read_text().split("\n"):
        v = line.split()
        if len(v) == 5:
            rows.append((int(v[0]), *map(float, v[1:])))
    return rows


def step_build(a):
    rng = np.random.default_rng(SEED)
    fa, la = a.root / "frames" / "A", a.root / "labels" / "A"
    pairs = [(p, la / (p.stem + ".txt")) for p in images_in(fa) if (la / (p.stem + ".txt")).exists()]
    if a.corrected_list:  # optional: only frames you actually corrected (one stem per line)
        keep = set(Path(a.corrected_list).read_text().split())
        pairs = [x for x in pairs if x[0].stem in keep]
    if len(pairs) < 20:
        raise SystemExit(f"only {len(pairs)} labelled clip-A frames. Label more (aim for 100-150).")
    if len(pairs) < 60:
        log(f"WARNING: {len(pairs)} labelled frames is few. 100-150 is the target.")
    log(label_check(a.root, "A", [p.stem for p, _ in pairs]))
    pairs.sort(key=lambda x: x[0].stem)  # name holds the time, so this is time order
    n_val = max(int(len(pairs) * a.val_frac), 5)
    gap = 2  # drop 2 frames at the boundary so val is not a near-copy of the last train frame
    train, val = pairs[:-(n_val + gap)], pairs[-n_val:]
    d = a.root / "data"
    if d.exists():
        shutil.rmtree(d / "images", ignore_errors=True)
        shutil.rmtree(d / "labels", ignore_errors=True)
    stats = {"train_orig": 0, "train_weather": 0, "train_dehazed": 0, "val": 0}
    kinds = {}

    def put(split, name, img, lab):
        (d / "images" / split).mkdir(parents=True, exist_ok=True)
        (d / "labels" / split).mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(d / "images" / split / f"{name}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 92])
        shutil.copy(lab, d / "labels" / split / f"{name}.txt")  # weather does not move boxes

    for p, lab in train:
        img = cv2.imread(str(p))
        put("train", p.stem, img, lab)
        stats["train_orig"] += 1
        for k in range(a.weather_copies):
            w, kind = random_weather(img, rng)
            kinds[kind] = kinds.get(kind, 0) + 1
            put("train", f"{p.stem}_w{k}_{kind}", w, lab)
            stats["train_weather"] += 1
            if a.dehazed_copies and "haze" in kind:  # teach the detector what DCP output looks like
                put("train", f"{p.stem}_w{k}_{kind}_dcp", dehaze_dcp(w), lab)
                stats["train_dehazed"] += 1
    for p, lab in val:  # val = clear + one misty copy, so best.pt is picked for both
        img = cv2.imread(str(p))
        put("val", p.stem, img, lab)
        put("val", p.stem + "_mist", make_condition(img, "mist_medium", stable_seed(p.stem, "val")), lab)
        stats["val"] += 2
    # guard: clip B must never be in training
    leaked = [x for x in (d / "images").rglob("B_*")]
    assert not leaked, f"clip B frames found in training data: {leaked[:3]}"
    (d / "data.yaml").write_text(
        f"path: {d}\ntrain: images/train\nval: images/val\nnames:\n" +
        "".join(f"  {i}: {n}\n" for i, n in enumerate(CLASSES)))
    log(f"dataset at {d}: {stats}; weather kinds {kinds}; time split train<={train[-1][0].stem} val>={val[0][0].stem}")


def step_train(a):
    from ultralytics import YOLO
    data = a.root / "data" / "data.yaml"
    if not data.exists():
        raise SystemExit("run `build` first")
    model = YOLO(str(a.weights))
    assert_finite(model, str(a.weights))
    log(f"fine-tuning {a.weights} (classes {model.names} -> {CLASSES}; the class head is re-made for 4 classes)")
    model.train(
        data=str(data), imgsz=a.imgsz, epochs=a.epochs, batch=a.batch, workers=a.workers,
        optimizer="AdamW", lr0=a.lr0, cos_lr=True, warmup_epochs=2,
        # AdamW with the default bias warm-up lr (0.1) can blow up to NaN; keep warm-up at lr0
        warmup_bias_lr=a.lr0, amp=a.amp,  # full precision by default: the only setting proven on your T4
        freeze=a.freeze, patience=a.patience, close_mosaic=5, seed=SEED, deterministic=True,
        # small rotation/shift: robustness to a slightly drifted camera (the alignment checker handles big drift)
        degrees=2.0, translate=0.05, scale=0.3, fliplr=0.5, hsv_v=0.4, hsv_s=0.5,
        project=str(a.root / "runs"), name=a.name, exist_ok=True, plots=not a.no_plots, device=a.device,
    )
    run = a.root / "runs" / a.name
    rc = run / "results.csv"
    if rc.exists():
        rows = [l.split(",") for l in rc.read_text().strip().split("\n")[1:]]
        if rows and any("nan" in v.strip().lower() for v in rows[-1][2:5]):
            log("TRAINING FAILED: loss is NaN. If you used --amp, drop it. Otherwise try --lr0 0.0005. "
                "Send the error text if it still fails.")
        else:
            log(f"trained {len(rows)} epochs")
    best = run / "weights" / "best.pt"
    if best.exists():
        shutil.copy(best, a.root / "weights" / "failsafe_best.pt")
        log(f"best weights -> {a.root / 'weights' / 'failsafe_best.pt'} (run folder {run}: args.yaml, results.csv)")
    else:
        log(f"no best.pt found in {run}; check the training log above")


# ---------------- evaluation ----------------
def _iou(b, g):
    ix = max(0.0, min(b[2], g[2]) - max(b[0], g[0]))
    iy = max(0.0, min(b[3], g[3]) - max(b[1], g[1]))
    inter = ix * iy
    u = (b[2] - b[0]) * (b[3] - b[1]) + (g[2] - g[0]) * (g[3] - g[1]) - inter
    return inter / u if u > 0 else 0.0


def ap50(preds, gts, ncls=len(CLASSES)):
    """preds/gts: {img: [(cls, conf, x1,y1,x2,y2)]} / {img: [(cls, x1,y1,x2,y2)]}. Same metric for both models."""
    aps = {}
    for c in range(ncls):
        g = {k: [b for b in v if b[0] == c] for k, v in gts.items()}
        npos = sum(len(v) for v in g.values())
        if npos == 0:
            continue
        used = {k: [False] * len(v) for k, v in g.items()}
        dets = sorted(((k, d) for k, v in preds.items() for d in v if d[0] == c), key=lambda x: -x[1][1])
        tp = np.zeros(len(dets))
        for i, (k, d) in enumerate(dets):
            best, bj = 0.5, -1
            for j, gb in enumerate(g.get(k, [])):
                if not used[k][j]:
                    o = _iou(d[2:], gb[1:])
                    if o >= best:
                        best, bj = o, j
            if bj >= 0:
                used[k][bj] = True
                tp[i] = 1
        if len(dets) == 0:
            aps[c] = 0.0
            continue
        ctp = np.cumsum(tp)
        rec = ctp / npos
        prec = ctp / np.arange(1, len(dets) + 1)
        mrec = np.concatenate([[0], rec, [1]])
        mpre = np.concatenate([[1], prec, [0]])
        mpre = np.maximum.accumulate(mpre[::-1])[::-1]
        idx = np.where(mrec[1:] != mrec[:-1])[0]
        aps[c] = float(np.sum((mrec[idx + 1] - mrec[idx]) * mpre[idx + 1]))
    return (float(np.mean(list(aps.values()))) if aps else float("nan")), aps


def recall_any_class(preds, gts, conf):
    """Share of true vehicles found by a box of ANY class (IoU >= 0.5, score >= conf). What counting needs."""
    found = total = 0
    for k, g in gts.items():
        used = [False] * len(g)
        total += len(g)
        for d in sorted((d for d in preds.get(k, []) if d[1] >= conf), key=lambda d: -d[1]):
            best, bj = 0.5, -1
            for j, gb in enumerate(g):
                if not used[j]:
                    o = _iou(d[2:], gb[1:])
                    if o >= best:
                        best, bj = o, j
            if bj >= 0:
                used[bj] = True
                found += 1
    return found / total if total else float("nan")


def density_buckets(gts):
    """Split test frames into sparse / medium / dense by TRUE vehicle count (thirds of this test set)."""
    n = np.array([len(v) for v in gts.values()])
    t1, t2 = int(np.percentile(n, 33)), int(np.percentile(n, 67))
    if t2 <= t1:
        t2 = t1 + 1
    lab = {k: ("sparse" if len(v) <= t1 else "medium" if len(v) <= t2 else "dense") for k, v in gts.items()}
    return lab, f"sparse <= {t1} vehicles, medium {t1 + 1}-{t2}, dense > {t2}"


def step_eval(a):
    from ultralytics import YOLO
    fb, lb = a.root / "frames" / "B", a.root / "labels" / "B"
    pairs = [(p, lb / (p.stem + ".txt")) for p in images_in(fb) if (lb / (p.stem + ".txt")).exists()]
    if a.corrected_list_b:
        keep = set(Path(a.corrected_list_b).read_text().split())
        pairs = [x for x in pairs if x[0].stem in keep]
    if len(pairs) < 10:
        raise SystemExit(f"only {len(pairs)} labelled clip-B frames; correct 30-50 for a fair test")
    if a.max_images:
        pairs = pairs[:a.max_images]
    gts = {}
    for p, lab in pairs:
        h, w = cv2.imread(str(p)).shape[:2]
        gts[p.stem] = [(c, (x - bw / 2) * w, (y - bh / 2) * h, (x + bw / 2) * w, (y + bh / 2) * h)
                       for c, x, y, bw, bh in read_labels(lab)]
    log(f"test set: {len(pairs)} clip-B frames, {sum(len(v) for v in gts.values())} boxes")
    log(label_check(a.root, "B", list(gts)))
    dens_of, dens_rule = density_buckets(gts)
    log("traffic density: " + dens_rule + " | frames: " +
        ", ".join(f"{b} {sum(1 for v in dens_of.values() if v == b)}" for b in ("sparse", "medium", "dense")))

    # 1) haze threshold for AUTO, chosen from OUR frames (unless given)
    sc = {c: [] for c in ("clear", "mist_light", "mist_medium", "mist_heavy", "lowlight")}
    for p, _ in pairs:
        img = cv2.imread(str(p))
        for c in sc:
            sc[c].append(haze_score(make_condition(img, c, stable_seed(p.stem, c))))
    for c, v in sc.items():
        print(f"   haze_score {c:12s} median {np.median(v):.3f}  p10 {np.percentile(v, 10):.3f}  p90 {np.percentile(v, 90):.3f}")
    th = a.haze_thresh if a.haze_thresh else round(float((np.percentile(sc["clear"], 95) + np.percentile(sc["mist_light"], 5)) / 2), 3)
    log(f"AUTO haze threshold = {th} {'(given)' if a.haze_thresh else '(midpoint clear p95 / light-mist p5; synthetic mist)'}")

    # 2) build every condition x mode image set once (identical pixels for both models)
    sets = {}
    for cond in CONDITIONS:
        for mode in MODES:
            d = a.root / "data" / "eval" / cond / mode
            d.mkdir(parents=True, exist_ok=True)
            applied = {"none": 0, "dcp": 0, "clahe": 0}
            for p, _ in pairs:
                out = d / (p.stem + ".jpg")
                img = make_condition(cv2.imread(str(p)), cond, stable_seed(p.stem, cond))
                img, what = enhance(img, mode, th)
                applied[what] += 1
                cv2.imwrite(str(out), img, [cv2.IMWRITE_JPEG_QUALITY, 95])
            sets[(cond, mode)] = (d, applied)
    log("evaluation image sets ready")

    # 3) run both models
    models = [("BEFORE (pretrained base)", a.before), ("AFTER (our fine-tune)", a.after)]
    rows, dens_rows, notes = [], [], []
    for label, wpath in models:
        if wpath is None or not Path(wpath).exists():
            log(f"WARNING: skip {label}: weights {wpath} not found (did training finish?)")
            continue
        model = YOLO(str(wpath))
        assert_finite(model, str(wpath))
        cmap = load_class_map(a.root, model.names)
        never = [CLASSES[c] for c in range(len(CLASSES)) if c not in set(cmap.values())]
        if never:
            notes.append(f"{label} has no class that maps to {never}, so it scores 0 on those classes by construction.")
        for (cond, mode), (d, applied) in sets.items():
            preds, cnt_err = {}, []
            paths = [d / (p.stem + ".jpg") for p, _ in pairs]
            for p, dets, _ in _predict(model, paths, a.imgsz, 0.001):
                m = [(cmap[c], s, *xy) for c, s, *xy in dets if cmap.get(c) is not None]
                preds[p.stem] = m
                cnt_err.append(abs(sum(1 for x in m if x[1] >= a.count_conf) - len(gts[p.stem])))
            mAP, per = ap50(preds, gts)
            gt_mean = np.mean([len(v) for v in gts.values()])
            rows.append({"model": label, "condition": cond, "enhance": mode, "mAP50": round(mAP, 4),
                         **{f"AP50_{CLASSES[c]}": round(v, 4) for c, v in per.items()},
                         "count_MAE": round(float(np.mean(cnt_err)), 2),
                         "count_err_pct": round(100 * float(np.mean(cnt_err)) / max(gt_mean, 1e-9), 1),
                         "auto_used": f"dcp {applied['dcp']}/clahe {applied['clahe']}/none {applied['none']}" if mode == "auto" else ""})
            log(f"{label:28s} {cond:12s} {mode:6s} mAP50 {mAP:.3f}  count MAE {np.mean(cnt_err):.2f}")
            for b in ("sparse", "medium", "dense"):
                ks = [k for k in gts if dens_of[k] == b]
                if not ks:
                    continue
                g = {k: gts[k] for k in ks}
                pr = {k: preds.get(k, []) for k in ks}
                signed = [sum(1 for x in pr[k] if x[1] >= a.count_conf) - len(g[k]) for k in ks]
                dens_rows.append({"model": label, "condition": cond, "enhance": mode, "density": b, "frames": len(ks),
                                  "true_vehicles_per_frame": round(float(np.mean([len(v) for v in g.values()])), 1),
                                  "mAP50": round(ap50(pr, g)[0], 4),
                                  "recall_any_class": round(recall_any_class(pr, g, a.count_conf), 3),
                                  "count_MAE": round(float(np.mean(np.abs(signed))), 2),
                                  "count_bias": round(float(np.mean(signed)), 2)})

    # 4) write results + the dehaze decision
    res = a.root / "results"
    res.mkdir(parents=True, exist_ok=True)
    keys = sorted({k for r in rows for k in r}, key=lambda k: (list(rows[0]).index(k) if k in rows[0] else 99, k))
    with open(res / "eval_results.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    if dens_rows:
        with open(res / "eval_density.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dens_rows[0]))
            w.writeheader()
            w.writerows(dens_rows)
    md = ["# FailSafe vision: before vs after (clip B, held out)", "",
          f"Test frames: {len(pairs)}. Weather is synthetic. Count error is per whole frame (conf >= {a.count_conf}).",
          f"AUTO = DCP when haze_score >= {th}, CLAHE when brightness < 60, else nothing.",
          label_check(a.root, "B", list(gts)), *notes, ""]
    for label in dict.fromkeys(r["model"] for r in rows):
        md += [f"## {label}", "", "| condition | " + " | ".join(f"{m} mAP50 / count MAE" for m in MODES) + " |",
               "|---|" + "---|" * len(MODES)]
        for cond in CONDITIONS:
            cells = []
            for m in MODES:
                r = next((r for r in rows if r["model"] == label and r["condition"] == cond and r["enhance"] == m), None)
                cells.append(f"{r['mAP50']:.3f} / {r['count_MAE']:.2f}" if r else "-")
            md.append(f"| {cond} | " + " | ".join(cells) + " |")
        md.append("")
    after = [r for r in rows if r["model"].startswith("AFTER")] or rows
    if after:
        def mean_over(conds, mode, key):
            v = [r[key] for r in after if r["condition"] in conds and r["enhance"] == mode]
            return float(np.mean(v)) if v else float("nan")
        hazy = ["mist_light", "mist_medium", "mist_heavy"]
        md += ["## Dehazing decision (from the numbers above, model: " + after[0]["model"] + ")", ""]
        for m in MODES:
            md.append(f"- {m:5s}: clear count MAE {mean_over(['clear'], m, 'count_MAE'):.2f}, "
                      f"mist count MAE {mean_over(hazy, m, 'count_MAE'):.2f}, mist mAP50 {mean_over(hazy, m, 'mAP50'):.3f}, "
                      f"low-light count MAE {mean_over(['lowlight'], m, 'count_MAE'):.2f}")
        base_mist = mean_over(hazy, "none", "count_MAE")
        base_clear = mean_over(["clear"], "none", "count_MAE")
        ok = [m for m in ("auto", "dcp") if mean_over(hazy, m, "count_MAE") < base_mist and
              mean_over(["clear"], m, "count_MAE") <= base_clear + 0.05]
        md += ["", f"**Recommendation: {'use ' + ok[0].upper() + ' at run time' if ok else 'do NOT dehaze (it did not lower the mist count error without hurting clear frames)'}.** "
               "Synthetic mist only; confirm on real misty footage if you get any.", ""]
        bc = [r for r in rows if r["model"].startswith("BEFORE") and r["condition"] == "clear" and r["enhance"] == "none"]
        ac = [r for r in rows if r["model"].startswith("AFTER") and r["condition"] == "clear" and r["enhance"] == "none"]
        if bc and ac:
            verdict = "better" if ac[0]["mAP50"] > bc[0]["mAP50"] else "NOT better - present the pretrained model with honest numbers"
            md.append(f"Fine-tune on clear frames: mAP50 {bc[0]['mAP50']:.3f} -> {ac[0]['mAP50']:.3f}, "
                      f"count MAE {bc[0]['count_MAE']:.2f} -> {ac[0]['count_MAE']:.2f} ({verdict}).")
    if dens_rows:
        md += ["", "## Dense traffic (clip B frames split by true vehicle count: " + dens_rule + ")", "",
               "recall = share of real vehicles found (any class). count bias < 0 means it UNDER-counts, "
               "which in a queue means it misses waiting vehicles.", "",
               "| model | condition / enhance | density | frames | true veh/frame | mAP50 | recall | count MAE | count bias |",
               "|---|---|---|---|---|---|---|---|---|"]
        for r in dens_rows:
            if (r["condition"], r["enhance"]) in (("clear", "none"), ("mist_heavy", "none"), ("mist_heavy", "auto")):
                md.append(f"| {r['model']} | {r['condition']} / {r['enhance']} | {r['density']} | {r['frames']} | "
                          f"{r['true_vehicles_per_frame']} | {r['mAP50']:.3f} | {r['recall_any_class']:.3f} | "
                          f"{r['count_MAE']:.2f} | {r['count_bias']:+.2f} |")
        md += ["", "All conditions and modes are in eval_density.csv."]
    (res / "eval_table.md").write_text("\n".join(md) + "\n")
    print("\n" + "\n".join(md))
    log(f"saved {res / 'eval_results.csv'}, {res / 'eval_density.csv'} and {res / 'eval_table.md'}")


# =====================================================================
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, required=True, help="project folder, e.g. /content/drive/MyDrive/FailSafe")
    sub = ap.add_subparsers(dest="step", required=True)

    s = sub.add_parser("weights")
    s.add_argument("--model", default="yolo11s.pt", help="pretrained base (default COCO YOLO11s)")

    s = sub.add_parser("names")
    s.add_argument("--weights", type=Path, default=None)
    s.add_argument("--overwrite", action="store_true")

    s = sub.add_parser("extract")
    s.add_argument("--clip-a", type=Path, default=None)
    s.add_argument("--clip-b", type=Path, default=None)
    s.add_argument("--every", type=float, default=2.0, help="seconds between frames")

    s = sub.add_parser("prelabel")
    s.add_argument("--weights", type=Path, default=None)
    s.add_argument("--clips", nargs="+", default=["A", "B"])
    s.add_argument("--imgsz", type=int, default=960)
    s.add_argument("--conf", type=float, default=0.25)
    s.add_argument("--overwrite", action="store_true", help="replace existing (maybe corrected!) labels")

    s = sub.add_parser("build")
    s.add_argument("--val-frac", type=float, default=0.2)
    s.add_argument("--weather-copies", type=int, default=2, help="synthetic weather copies per train frame")
    s.add_argument("--dehazed-copies", action="store_true", help="also add DCP-dehazed versions of misty copies")
    s.add_argument("--corrected-list", default=None, help="text file of frame names you corrected (optional)")

    s = sub.add_parser("train")
    s.add_argument("--weights", type=Path, default=None)
    s.add_argument("--imgsz", type=int, default=960)
    s.add_argument("--epochs", type=int, default=40)
    s.add_argument("--batch", type=int, default=16)
    s.add_argument("--lr0", type=float, default=0.001)
    s.add_argument("--freeze", type=int, default=10)
    s.add_argument("--patience", type=int, default=10)
    s.add_argument("--workers", type=int, default=2)
    s.add_argument("--device", default=None, help="0 for GPU, cpu for CPU (default: auto)")
    s.add_argument("--name", default="finetune")
    s.add_argument("--no-plots", action="store_true")
    s.add_argument("--amp", action="store_true", help="16-bit mixed precision (faster, less memory; default off)")
    s.add_argument("--no-amp", action="store_true", help="kept for old notebooks; full precision is now the default")

    s = sub.add_parser("eval")
    s.add_argument("--before", type=Path, default=None)
    s.add_argument("--after", type=Path, default=None)
    s.add_argument("--imgsz", type=int, default=960)
    s.add_argument("--count-conf", type=float, default=0.35)
    s.add_argument("--haze-thresh", type=float, default=None)
    s.add_argument("--max-images", type=int, default=None)
    s.add_argument("--corrected-list-b", default=None)

    a = ap.parse_args()
    a.root = a.root.resolve()
    if getattr(a, "weights", "x") is None:
        a.weights = a.root / "weights" / "base.pt"
    if a.step == "eval":
        a.before = a.before or a.root / "weights" / "base.pt"
        a.after = a.after or a.root / "weights" / "failsafe_best.pt"
    random.seed(SEED)
    np.random.seed(SEED)
    {"weights": step_weights, "names": step_names, "extract": step_extract, "prelabel": step_prelabel,
     "build": step_build, "train": step_train, "eval": step_eval}[a.step](a)


if __name__ == "__main__":
    main()
