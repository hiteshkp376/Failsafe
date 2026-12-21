# Vision training: how to run it (v3, 20 Dec 2026)

Files: `failsafe_master.py` (one script, steps as sub-commands) and `failsafe_finetune.ipynb` (Colab, runs the steps in order).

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
- **Repo status:** `vision/colab/` in this repo still holds v3 of `failsafe_master.py` and the notebook. The v4 files and `live_camera.py` are on the laptop / Drive.

## Honest limits
- Weather is synthetic.
- Counts are per frame, not per zone.
- The AUTO threshold is chosen from synthetic mist.
- "Stopped" is decided by the run-time tracker, not the detector.
- If the fine-tune doesn't beat the base model, say so.

## Still to do
- Wire `camera_alignment.py` (AlignmentGate) into the run-time pipeline: drop counts on BAD/UNKNOWN, shift zones on WARN.
