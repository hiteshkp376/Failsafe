# M4 vision: plan for one or two clips

## The decision
Start from an Indian-road model that already exists (IISc UVH-26), then adapt it to YOUR camera
view with a small labelled set from your own clip(s). Your own work = the fine-tune, the zone
counting, the camera-health check, the before/after numbers. Do not present the IISc model as yours.
If the final-round rules ban pretrained models, see "If pretrained is banned" below.

## What you need to record (small)
- 1 or 2 clips of 5-10 minutes from a raised, fixed spot looking along one approach.
  One clip should include dusk or heavy shade. A second, different clip makes the best test set.
- A clip gives plenty of frames: 10 min at 1 frame / 2 s = 300 frames. They are near-duplicates,
  which is why make_dataset.py splits by time and not at random.
- You do not need 300 labelled frames. 60-150 corrected frames is enough to adapt a model that is
  already trained on Indian CCTV. Labelling with pre-labels takes roughly 1-2 min per frame.

## Order of work
1. Tier 0 (30 min, no training): run the IISc weights on your clip, look at it. If it already
   counts well, you have a working detector today.
2. extract_frames -> prelabel -> correct boxes (CVAT / Roboflow / LabelImg) -> make_dataset.
3. Tier 1: finetune.py on Colab. Then eval_counts.py BEFORE and AFTER on the held-out frames.
4. draw_zones.py for each approach, then run_on_clip.py --post to feed J1 in the demo.
5. Night/rain: run camera_health() on your dusk frames, write down thresholds you chose, and show
   the controller falling back when it reports blind. This is your answer to "what about night".

## Tracking and dehazing (added 17 Dec)
- `tracker.py`: own IoU tracker. Gives vehicles IDs, keeps counting a vehicle for a few frames when the
  detector misses it, marks vehicles as stopped, so `queued` = stopped vehicles in the zone (that is the
  queue), plus a line counter for arrivals/departures. Run the clip at about 5 fps. Thresholds are guesses.
  ByteTrack from ultralytics (`model.track`) is an alternative; not wired in, not tested here.
- `dehaze.py`: dark-channel-prior dehazing (classical, no weights, about 0.07 s per 1080p frame on 2 CPU cores).
  Mode `auto` applies it only when `haze_score` is high (threshold 0.30 is a guess, check it on your frames).
  A dehazed frame is treated as weaker evidence (camera confidence capped at 0.65), so the ladder leans on radar.
- `augment_weather.py`: synthetic haze / low light / rain on your frames, labels copied.
- `pipeline.py`: frame -> haze -> dehaze -> health -> detector -> tracker -> zone count + queued -> messages.
  A blind frame sends nothing; the junction treats a silent feed as a blind camera.
- DECIDE WITH NUMBERS: `eval_counts.py ... --dehaze off`, then `--dehaze on`, then `--dehaze auto`, on hazy frames
  (synthetic from augment_weather.py, or real misty footage if you get any). Keep dehazing only if the
  count error drops. On synthetic haze only the image gets closer to the clear one (mean error about 72 -> 18);
  that is NOT proof the detector improves.

## Datasets and models (checked on the web 17 Dec 2026; re-check licences before relying on them)
| Name | What | Licence / access | Fit for you |
|---|---|---|---|
| UVH-26 (IISc) | 26,646 images, 1080p, ~2,800 Bengaluru Safe City CCTV cameras, 1.8 M boxes, 14 classes (card lists 13: Hatchback, Sedan, SUV, MUV, Bus, Truck, Three-wheeler, Two-wheeler, LCV, Mini-bus, Tempo-traveller, Bicycle, Van), COCO JSON, 90 GB, daytime 06:00-18:00 only | Dataset CC BY 4.0; weights Apache-2.0 (Ultralytics code AGPL-3.0) | Best match. Cite the paper. |
| UVH-26 weights | YOLOv11-S/X, RT-DETRv2-S/X, DAMO-YOLO-T/L (MV variants; ST "coming soon"). Paper: up to 31.5 % mAP gain over COCO-trained | Apache-2.0 | Use YOLOv11-S (small, fast) |
| BMD-45 (IISc) | 45,986 images, 481,947 boxes, 3,679 Bengaluru CCTV cameras, 14 classes, daytime only, benchmarks YOLOv12-S etc. | Licence and weights NOT confirmed (card not readable) | Optional extra data |
| DriveIndia (IIT Hyderabad) | 66,986 images, 24 classes, YOLO format; mostly driving-camera view | Says "will be released" via TiHAN portal; not confirmed downloadable | Probably wrong viewpoint |
| Roboflow "Indian Vehicle Detection" projects | 10k-50k images, classes like Car, Bus, Bike, Auto-rickshaw, HCV | Licence not checked; unknown label quality | Fallback only |
| IDD, DATS, NITCAD, TIAND | Indian driving datasets | Not checked | Driver-view, not CCTV |

Neither UVH-26 nor BMD-45 has night footage, so night and rain are NOT covered by them.

## Tier 2 (only if you have time and the rules allow it): train your own model
Train a small detector (YOLO11-n or -s) starting from generic COCO weights on a few thousand
UVH-26 training images mapped to your 4 classes, on free Colab. Download only a subset, not the
90 GB (the repo has UVH-26-Train/ and UVH-26-Val/ folders; I could not see their contents, so check
the file layout first). This is a real "we trained it" claim, but expect lower accuracy than the
IISc model; report both. Do this after Tier 1 works, not instead of it.

## If pretrained is banned
Then Tier 2 with COCO-pretrained weights may also be banned. Ask the organisers one clear question:
"May we fine-tune a model pretrained on a public dataset, if we report our own training and results?"

## Check list before the final
- [ ] 1-2 clips recorded (one with dusk/shade)
- [ ] 60-150 frames corrected, split by time (or train clip A, test clip B)
- [ ] before/after count error on the held-out frames, plus after mAP
- [ ] zones drawn, J1 fed from the clip in the demo
- [ ] camera-health thresholds chosen on your own dark/blurred frames
- [ ] class_map.json checked against model.names (the script warns about unmapped names)
