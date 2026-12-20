"""Build the train/val folders from labelled frames WITHOUT leaking.

Frames from one clip are near-duplicates of their neighbours, so a random split
makes the "after" score look better than it is. This script splits by TIME:
the first part of each clip trains, the last part validates, and a gap of
frames between them is thrown away.

    python vision/make_dataset.py frames_clipA frames_clipB --out data --val 0.25 --gap 5

Each input folder holds   f00000.jpg + f00000.txt  (YOLO labels, 4 classes).
Frames must be named in time order (extract_frames.py does that).
If you have two clips, the better test is: train on clip A, validate on clip B
(use --val-clips B). That also shows how it copes with a different scene.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from typing import List, Tuple

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from vision.classes import CLASSES  # noqa: E402

IMG_EXT = (".jpg", ".jpeg", ".png")


def list_frames(folder: str) -> List[str]:
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(IMG_EXT)
                  and os.path.exists(os.path.join(folder, os.path.splitext(f)[0] + ".txt")))


def split_clip(names: List[str], val_frac: float, gap: int) -> Tuple[List[str], List[str]]:
    n = len(names)
    n_val = max(1, int(round(n * val_frac)))
    cut = n - n_val
    train = names[:max(0, cut - gap)]
    val = names[cut:]
    return train, val


def build(folders: List[str], out: str, val_frac: float = 0.25, gap: int = 5, val_clips: List[str] = None) -> dict:
    for sub in ("images/train", "images/val", "labels/train", "labels/val"):
        os.makedirs(os.path.join(out, sub), exist_ok=True)
    counts = {"train": 0, "val": 0}

    def put(folder, name, split):
        stem = os.path.splitext(name)[0]
        tag = os.path.basename(os.path.normpath(folder))
        shutil.copy(os.path.join(folder, name), os.path.join(out, f"images/{split}", f"{tag}_{name}"))
        shutil.copy(os.path.join(folder, stem + ".txt"), os.path.join(out, f"labels/{split}", f"{tag}_{stem}.txt"))
        counts[split] += 1

    for folder in folders:
        names = list_frames(folder)
        tag = os.path.basename(os.path.normpath(folder))
        if val_clips:
            for nme in names:
                put(folder, nme, "val" if tag in val_clips else "train")
        else:
            tr, va = split_clip(names, val_frac, gap)
            for nme in tr:
                put(folder, nme, "train")
            for nme in va:
                put(folder, nme, "val")
    with open(os.path.join(out, "data.yaml"), "w") as f:
        f.write(f"path: {os.path.abspath(out)}\ntrain: images/train\nval: images/val\nnames:\n")
        for i, c in enumerate(CLASSES):
            f.write(f"  {i}: {c}\n")
    return counts


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folders", nargs="+")
    ap.add_argument("--out", default="data")
    ap.add_argument("--val", type=float, default=0.25)
    ap.add_argument("--gap", type=int, default=5)
    ap.add_argument("--val-clips", nargs="*", default=None, help="folder names to use entirely as validation")
    a = ap.parse_args()
    print(build(a.folders, a.out, a.val, a.gap, a.val_clips))
