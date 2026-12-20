# Files that are NOT in git (download them yourself)

Weights, datasets and video clips are in `.gitignore` because they are large. Fetch them like this.

## Base vehicle detector: COCO YOLO11s (Ultralytics)

Decided 20 Dec 2026 (see `docs/process/vision-training-guide.md`). `failsafe_master.py weights` downloads `yolo11s.pt`, checks it for NaN/Inf values and saves it as `weights/base.pt`. Credit Ultralytics/COCO on the slide. The Ultralytics code is AGPL-3.0.

## Why not the IISc UVH-26 weights
The downloaded UVH-26 YOLOv11-S file had infinite batch-norm values (an overflowed checkpoint). It gave NaN loss on Colab and mAP50 = 0 in full precision. Kept here only for reference:

```
pip install -U huggingface_hub
hf download iisc-aim/UVH-26 --include "weights/YOLOv11-S/*" --local-dir uvh26_repo
```

UVH-26 dataset (still images only, no video, about 90 GB, CC BY 4.0): https://huggingface.co/datasets/iisc-aim/UVH-26. Cite arXiv:2511.02563 if used.

## Video clips (clip A = train, clip B = test)

Keep in `clips/` on the team Google Drive `FailSafe/` folder, not in git. Never put clip B frames into training. Write down where each clip comes from and credit it on the slide.

Options found on 20 Dec 2026 (check each licence before use):
- **Own footage** from a fixed spot (footbridge or flyover) in Chennai. Best option: it is the only one that is clearly ours, and the queue/stopped-vehicle logic needs a fixed camera.
- **Kaggle `arshadrahmanziban/traffic-video-dataset`**: Rajshahi, Bangladesh, 2 locations (Talaimari, Vodra), 7 MP4s, about 880 MB. Talaimari for A, Vodra for B.
- **AAU RainSnow** (Kaggle, Aalborg University): 22 five-minute surveillance videos from 7 intersections in rain, snow and at night. Use only to test camera health and dehazing on real bad weather, not for fine-tuning (no Indian vehicle types).
- **Pune Heterogeneous Traffic Count** (Mendeley, DOI 10.17632/xnf2k6n288.1): counts only, no video. Possible real demand for SUMO.

The frames used for the 20 Dec code test came from a moving, road-level camera. They are fine for detector labels but not for queue measurements.

Download from Kaggle in Colab:
```python
!pip install kagglehub
import kagglehub
print(kagglehub.dataset_download("arshadrahmanziban/traffic-video-dataset"))
```
If it asks for a key, use Kaggle -> Settings -> API -> Create New Token. Never commit `kaggle.json`.

## SUMO network
The Chennai OSM Web Wizard map (around lat 13.05, lon 80.24) and `adaptive_tls.py` are on Hitesh's laptop (`D:\Srikakulam`). Copy `osm.net.xml.gz`, `osm.sumocfg`, the route files and `adaptive_tls.py` into `sim/` and commit them (they are small enough for git).

## Also keep on a pen drive for the finale
Code, SUMO installer, weights, the OSM extract of the corridor, and the backup video.
