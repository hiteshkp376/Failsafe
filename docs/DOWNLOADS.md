# Files that are NOT in git (download them yourself)

Weights, datasets and video clips are in `.gitignore` because they are large. Fetch them like this.

## UVH-26 vehicle detector weights (IISc, Apache-2.0)

Model page: https://huggingface.co/iisc-aim/UVH-26 (about 2.37 GB for the whole repo)

```
pip install -U huggingface_hub
# whole repo
hf download iisc-aim/UVH-26 --local-dir uvh26_repo
# or only the weights folder
hf download iisc-aim/UVH-26 --include "weights/*" --local-dir uvh26_repo
```

We start from the YOLOv11-S variant. `failsafe_master.py weights` (see `docs/process/vision-training-guide.md`) can also fetch it into `weights/uvh26_base.pt`. If it cannot pick the right file, re-run it with `--file`.

The exact file names in the `weights/` folder have not been checked here. Look at the folder on Hugging Face first.

## UVH-26 dataset (optional, about 90 GB)

https://huggingface.co/datasets/iisc-aim/UVH-26 (CC BY 4.0). Do not download all of it. If you want a subset, check the folder layout (`UVH-26-Train/`, `UVH-26-Val/`) first.

## Our own footage

`clips/clipA.mp4` (train) and `clips/clipB.mp4` (test) live on the team Google Drive in the `FailSafe/` folder, not in git. Never put clip B frames into training.

## Also keep on a pen drive for the finale
Code, SUMO installer, weights, the OSM extract of the corridor, and the backup video.

## Citation
Sharma, A. et al. The Urban Vision Hackathon Dataset and Models: Towards Image Annotations and Accurate Vision Models for Indian Traffic. arXiv:2511.02563.
