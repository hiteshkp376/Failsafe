# Vision training: how to run it (v3, 20 Dec 2026)

Files: `failsafe_master.py` (one script, steps as sub-commands) and `failsafe_finetune.ipynb` (Colab, runs the steps in order).

> **Repo status:** `vision/colab/` holds the v3 script and notebook. The v4 to v6 changes below (night sets, background pictures, `nightcheck`, `live_camera.py`) are on Hitesh's laptop and are **not in this repo yet**.

- **Base model:** COCO YOLO11s from Ultralytics. Credit Ultralytics/COCO.
- **Our work:** fine-tune on our clip, synthetic mist/rain/low-light copies, a dehaze decision based on the numbers, before/after and dense-traffic tables.

## Why not IISc UVH-26 (decided 20 Dec)
- The downloaded UVH-26 YOLOv11-S file is an epoch-4 checkpoint with 584 infinite batch-norm variances in 20 layers. Its finite values sit just under the 16-bit limit, so they overflowed when it was saved.
- On the T4 with AMP it gave NaN loss from epoch 1.
- In full precision on CPU the loss stayed finite, but the model scored mAP50 = 0, because the infinite values switch those layers off.
- COCO yolo11s on the same data trained normally: mAP50 0.47 to 0.66 in 3 epochs on Colab (full precision).
- The script now checks every weights file for NaN/Inf and refuses broken ones.

## Steps
1. `weights`: downloads yolo11s.pt, checks it, and saves it as `weights/base.pt`.
2. `names --overwrite`: writes the COCO class map: bicycle and motorcycle to two_wheeler, car to car, bus and truck to heavy. COCO has no auto-rickshaw class, so the BEFORE model scores 0 on auto by construction.
3. `extract`: 1 frame every 2 s.
4. `prelabel`: also keeps an untouched copy in `labels_pre/`. For existing labels, copy them there by hand before correcting (a notebook cell does this).
5. By hand: correct the boxes. Box every vehicle, including stopped, queued and partly hidden ones.
6. `build`: time split, 2 weather copies per frame, DCP copies of the misty ones. It warns if the labels are unchanged from the pre-labels.
7. `train`: imgsz 960, 40 epochs, batch 16, AdamW lr 0.001, freeze 10, seed 0, full precision by default (`--amp` is optional).
8. `eval`: BEFORE vs AFTER, 6 weather conditions x 4 enhancement modes, plus sparse/medium/dense traffic. Dense traffic is reported as recall (any class), count error and count bias. A negative bias means it under-counts the queue.

## Status on 20 Dec
- The labels uploaded as "corrected" (folders A and B, 86 files each) were identical to the pre-labels. They still need correcting.
- Code test on the real clip frames with the real COCO model on CPU passed: 2 epochs at 640, 30 test frames. Those numbers are not results, because the labels are uncorrected and the run was short.
- The frames come from a moving, road-level camera (Bengali signage visible). Stopped-vehicle and queue measurements need a fixed camera clip recorded by the team.

## v4 night update (22 Dec)
- `build`: new `night` weather kind (weighted x2): dark blue-cast scene, white headlights or red tail lights placed on every labelled vehicle, street lamps, soft bloom, short glare streaks, sensor noise. Val now has clear, misty and night copies of each frame.
- `eval`: new `night` condition (7 conditions x 5 modes). Clip-B frames that are already dark (brightness < 60) get their own "Real night frames" table and `eval_real_night.csv`. The table ends with a dark-frame recommendation (`--auto-dark lowlight | clahe | none`), decided on real night frames when there are 10 or more, otherwise on synthetic night.
- New enhancement `lowlight`: light denoise, gamma lift toward mean 0.40, soft CLAHE (clip 1.5). AUTO now checks darkness first, then haze, because DCP on night frames boosts noise and glare.
- `live_camera.py` has `--enhance lowlight`, `--auto-dark` and `--dark-thresh`.
- The notebook (v4) now has extract switched on and a `prelabel` cell. When replacing the videos, delete the old `labels_pre/` first.
- Tested on CPU: build, a 1-epoch train, eval with and without dark clip-B frames, and live_camera on a dark video. These were code checks, not results.
- To actually improve night: label real night frames in clip A, and put 10 or more in clip B.

## Two traps found on 24 Dec
- **Roboflow reorders classes alphabetically** (0 auto, 1 car, 2 heavy, 3 two_wheeler). Our order is 0 two_wheeler, 1 auto, 2 car, 3 heavy. Never copy an export straight into `labels/`; remap the numbers and rename files back to the frame names first.
- **A new `extract` overwrites frames with the same names.** The 31 night frames of the new clip B replaced day frames B_000000000 to B_000060000, so the last eval mixed day pictures, night pictures and COCO pre-labels. Its numbers are not results. Night sets need their own names (`NB_`, `NA_`). The code does not read them yet.
- Day clip B is recovered: 82 corrected frames (99 two_wheeler, 295 auto, 17 car, 24 heavy). Clip A still has to be recovered from its Roboflow export.

## v5 (24 Dec): real night sets and night check
- Folders: `A` (day train, 86), `B` (day test, 82), `NA` (night train, lit highway, 33), `NB` (night test, 27). Class order 0 two_wheeler, 1 auto, 2 car, 3 heavy everywhere. Day A labels were picked from two conflicting Roboflow copies and still need a pass.
- `build` = A + NA, each split in time; NA gets only mist/rain copies (already dark). Refuses B_/NB_ files in training. Ablation flags: `--no-synthetic-night`, `--no-real-night`, `--data-name`.
- `train --data-name --save-as` lets a second model train without overwriting the first.
- `eval`: synthetic conditions on B; real night on NB (all enhancement modes). Dark-frame recommendation now decided on mAP50 (+0.02 needed), not count error.
- `nightcheck`: on NB, (1) does AUTO notice night, (2) every model x {none, clahe, lowlight, auto}, (3) one verdict per night addition: synthetic night copies (needs `failsafe_nosyn.pt`), low-light enhance, AUTO, fine-tune vs base. Verdict needs mAP50 to move 0.02+ and more frames to agree (per-frame F1). (4) pictures in `results/night_check/`.
- Known: lit-highway night (NA, brightness ~88-102) is above the 60 dark threshold, so AUTO does not apply the low-light step there.
- extract now refuses to overwrite existing frames and has `--clip-na/--clip-nb`.

## v6 (24 Dec evening): background pictures (pictures with no vehicle)
- **Why:** the webcam test showed the v4 model boxing people and a yellow/red wall switchboard as `auto`, `two_wheeler` and `heavy`. Reproduced with the user's own `failsafe_best.pt` (trained 24 Dec 14:47 IST on v4 code, stopped at epoch 28 of 40, val mAP50 about 0.57): on `out.mp4` 66% of 429 frames drew a vehicle box in a room with none (auto 51%, two_wheeler 30%, heavy 18%, car 3%), scores up to 0.92, so a higher `--conf` does not fix it. The model fits its training labels well; it had never seen a picture without a vehicle.
- **Folders:** `frames/BG` = no-vehicle pictures, used in training with empty labels. `frames/BGT` = no-vehicle pictures from another place, never trained on, only for the false-alarm test.
- **`extract --clip-bg video.mp4 --clip-bgt video.mp4`**: 1 picture per second by default (use `--every 1`), longest side cut to 1280, refuses to overwrite.
- **`build`:** BG is added automatically (second copy in mist/rain/dim light, never night). Leaves out any picture where the COCO model sees a bicycle/motorbike/car/bus/truck (`--bg-keep-flagged` overrides). Stops if BG holds a byte-identical copy of a B or NB frame. Stays at or below 25% of the training set. Last 20% by name goes to val (needs 10+ pictures). Saves the split in `data/bg_split.json`. Flags: `--no-bg`, `--bg-copies`, `--bg-max-frac`.
- **`eval`:** new first table, false alarms: share of no-vehicle pictures with a box at score 0.35 or more, BEFORE vs AFTER. Rule of thumb (a guess): up to 5% OK, 5-20% MIXED, more BAD. Uses BGT if present, else the held-out part of BG (slightly optimistic). Writes `results/eval_false_alarms.csv`. Says "NOT MEASURED" if there are no pictures.
- **Notebook v6:** cell 4b extracts `clips/bg.mp4` and `clips/bgt.mp4` and shows thumbnails to check; the folder check prints the BG/BGT counts.
- **Tested on CPU only** (stand-in pictures, 1-epoch model): flagged picture left out, test-copy guard stops the build, 25% cap, no-BG warning, `--no-bg`, 4K video extraction, all three eval branches. The false-alarm numbers from that run mean nothing. Whether BG actually removes the false boxes is not yet measured; it needs the user's real room pictures.
- **Limit:** BG teaches "not a vehicle" for the kinds of places it shows. Record BG in the demo place; use another place for BGT.
- **Also found:** in clip A frame `A_000074000` motorbikes with riders are boxed `auto` and green three-wheelers `heavy`/`two_wheeler`. Clip A still needs a label pass.

## Honest limits
- Weather is synthetic.
- Counts are per frame, not per zone.
- The AUTO threshold is chosen from synthetic mist.
- "Stopped" is decided by the run-time tracker, not the detector.
- If the fine-tune doesn't beat the base model, say so.

## Still to do
- Wire `camera_alignment.py` (AlignmentGate) into the run-time pipeline: drop counts on BAD/UNKNOWN, shift zones on WARN.
