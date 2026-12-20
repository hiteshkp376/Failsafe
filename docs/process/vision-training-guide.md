# Vision training: how to run it (20 Dec 2026)

Files: `failsafe_master.py` (one script, steps as sub-commands) and `failsafe_finetune.ipynb` (Colab, runs the steps in order). Base model: IISc UVH-26 YOLOv11-S (credit IISc). Our work: fine-tune on our clip, synthetic mist/rain/low-light copies, dehaze decision from numbers, before/after table.

## Setup
- Google Drive folder `FailSafe/` holding `failsafe_master.py`, `clips/clipA.mp4` (train) and `clips/clipB.mp4` (test).
- Colab: runtime set to T4 GPU, open the notebook, run the cells top to bottom.

## Steps
1. `weights`: downloads the UVH-26 YOLOv11-S weights to `weights/uvh26_base.pt`. If it can't pick the file, re-run with `--file`.
2. `names`: writes `class_map.json` mapping UVH-26 classes to two_wheeler / auto / car / heavy. Check it by eye. The proposed map is: Hatchback, Sedan, SUV, MUV, Van -> car; Bus, Truck, LCV, Mini-bus, Tempo-traveller -> heavy; Three-wheeler -> auto; Two-wheeler, Bicycle -> two_wheeler.
3. `extract`: 1 frame every 2 s from both clips.
4. `prelabel`: the pretrained model draws boxes. It never overwrites existing labels.
5. By hand: correct the boxes in Roboflow, CVAT or LabelImg (YOLO format). Targets: 100-150 clip-A frames and 30-50 clip-B frames.
6. `build`: splits clip A by time (last 20 % is val), adds 2 weather copies per frame plus DCP-dehazed versions of the misty copies, and checks that no clip-B frames got in.
7. `train`: imgsz 960, 40 epochs, batch 16, AdamW lr 0.001, freeze 10, patience 10, seed 0, small rotate/shift augmentation. Output: `weights/failsafe_best.pt`.
8. `eval`: BEFORE vs AFTER on clip B in 6 conditions (clear, mist light/medium/heavy, rain, low light), each with 4 enhancement options (none, DCP, CLAHE, AUTO). Reports mAP50, per-class AP and count error, and writes `results/eval_table.md` with a dehaze recommendation.

## Checked here (CPU dry run on synthetic frames, not real footage)
- Every step runs end to end.
- Our mAP50 matched Ultralytics' validator: 0.979 vs 0.978.
- AUTO picked DCP for misty frames, CLAHE for low-light frames and nothing for clear or rain frames.
- Not tested: real UVH-26 weights, real footage, Colab itself.

## Honest limits
- Mist, rain and low light are synthetic.
- Count error is per whole frame, not per zone.
- The AUTO haze threshold is chosen from synthetic mist.
- If the fine-tune doesn't beat the pretrained model, say so and present the pretrained model with honest numbers.

## Still to do
- Wire `camera_alignment.py` (AlignmentGate) into the run-time pipeline: drop counts when the status is BAD or UNKNOWN, and shift the zones when it is WARN.
