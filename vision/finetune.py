"""Fine-tune the pretrained detector on YOUR labelled frames (4 classes).

UNTESTED HERE (needs ultralytics + a GPU such as free Colab).

Steps:
  1. python vision/extract_frames.py clip.mp4 frames/ --every 2
  2. python vision/prelabel.py frames/ --weights UVH-26-MV-YOLOv11-S.pt   (then correct the boxes)
  3. python vision/make_dataset.py frames/ --out data            (time split, no leakage)
  4. python vision/finetune.py --weights UVH-26-MV-YOLOv11-S.pt --data data/data.yaml
  5. BEFORE / AFTER on the same val frames, with the count error that matters:
     python vision/eval_counts.py data/images/val data/labels/val --zones zones.json --weights UVH-26-MV-YOLOv11-S.pt
     python vision/eval_counts.py data/images/val data/labels/val --zones zones.json --weights runs/detect/train/weights/best.pt

Why no "BEFORE mAP" here: the pretrained model has 13-14 classes and yours has 4, so
its mAP against your labels is not comparable. The count error in step 5 is, because
class_map.json folds the 13-14 classes into your 4 before counting.

With few frames (50-150): freeze the backbone for the first epochs (freeze=10) so it
adapts to your camera without forgetting, keep epochs modest, and watch the val
score; if it drops after epoch ~15, use the best.pt (saved automatically).
"""
import argparse

from ultralytics import YOLO

ap = argparse.ArgumentParser()
ap.add_argument("--weights", required=True, help="pretrained weights file")
ap.add_argument("--data", required=True, help="data/data.yaml written by make_dataset.py")
ap.add_argument("--epochs", type=int, default=40)
ap.add_argument("--imgsz", type=int, default=640)
ap.add_argument("--freeze", type=int, default=10, help="layers to freeze (0 = none)")
a = ap.parse_args()

model = YOLO(a.weights)
model.train(data=a.data, epochs=a.epochs, imgsz=a.imgsz, patience=10, freeze=a.freeze,
            hsv_v=0.5, mosaic=1.0, degrees=0.0, fliplr=0.5)     # brightness jitter helps dusk/rain
after = model.val(data=a.data, imgsz=a.imgsz, verbose=False)
print(f"AFTER   mAP50 = {after.box.map50:.3f}   mAP50-95 = {after.box.map:.3f}   (4 classes, your val frames)")
