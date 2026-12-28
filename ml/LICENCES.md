# ML Models & Datasets — Licence Register (Task B0)

Every model and dataset inspected or used in `ml/` is listed below with its **verified** licence as observed directly from its repository, model card, or embedded metadata.

## Models

| Model | Source | Format & Size | Verified Licence | Notes / Risks |
| --- | --- | --- | --- | --- |
| **`DarshanM0di/potholedetect`** (`best (3).onnx`) — **used in B0 benchmark** | https://huggingface.co/DarshanM0di/potholedetect | ONNX (`640x640`, end-to-end NMS `[1, 300, 6]`), **4.74 MB** | **Conflict:** HF card tags `mit`, **but embedded ONNX metadata explicitly states `AGPL-3.0 License (https://ultralytics.com/license)`** | Built with Ultralytics YOLO26n (`8.4.14`). Embedded metadata references `/datasets/archive-18/data.yaml`, whose upstream dataset/licence is **not documented** on the model card. Safe for internal B0 evaluation; **do not ship in production without resolving AGPL-3.0 and training-data provenance.** |
| **`dronefreak/rdd2022-rfdetr-small`** — **recommended non-AGPL candidate** | https://huggingface.co/dronefreak/rdd2022-rfdetr-small | PyTorch (`checkpoint_best_total.pth` / `model.safetensors`), 32.1M params, 512 px | **Apache-2.0** (RF-DETR Small + DINOv2 base); trained on RDD2022 (**CC BY-SA 4.0**) | No AGPL dependency. Reports 74.86% mAP@50 for `pothole` on RDD2022 test split (DetectionBench). **Shipped 22 Dec 2026** as `web/public/models/rfdetr_small_rdd2022.int8.onnx` (our int8 ONNX export, 36 MB). On the India eval set it found 16 of 25 potholes with 2 false alarms at threshold 0.30; see README. |
| **`rfdetr_small_mixed`** (ours) — **in the web demo since 24 Dec 2026** | `ml/train_mixed_colab.ipynb` | int8 ONNX, 36 MB, 512 px, one class (`pothole` = 0) | **Apache-2.0** (base model); trained on BharatPotHole + RDD2022 India train (**CC BY-SA 4.0**) | Fine-tuned from `dronefreak/rdd2022-rfdetr-small`, epoch 21 of 35 (GPU quota ran out). Fails the Chennai check of the pass test (11 of 32 clean streets flagged); demo use only. See README. |
| **CLIP ViT-B/16** — **the second look, since 28 Dec 2026** | https://huggingface.co/Xenova/clip-vit-base-patch16 (from `openai/clip-vit-base-patch16`) | int8 ONNX picture model, 87 MB, fetched at build time | **MIT** (OpenAI CLIP repository) | Only marks complaints as doubtful. OpenAI's model card advises testing before any deployment; see `docs/ML_DOCUMENTATION.md`. |
| **Ultralytics YOLOv8 / v11 / v12 / 26** *(framework reference)* | https://github.com/ultralytics/ultralytics | PyTorch / ONNX | **AGPL-3.0** (or paid commercial licence) | Flagged per `docs/PERSON-B.md`. Use only if both developers explicitly accept AGPL-3.0 obligations. |

## Datasets

- **BharatPotHole** (fine-tuning, chosen 23 Dec 2026): https://www.kaggle.com/datasets/surbhisaswatimohanty/bharatpothole
  is listed on Kaggle as **CC BY-SA 4.0**. Its `data.yaml` names the source as Roboflow `yolo-ewrwa/dashcam-mg6en` v14,
  licence **CC BY 4.0**. It holds Indian forward-facing dashcam frames with faces and plates blurred, one class `pothole`,
  YOLO labels, 845 MB, about 7.1k images. Credit: Sahoo, Mohanty, Mishra, *iWatchRoad* (arXiv:2508.10945). The
  iWatchRoad **code** repository is CC BY-NC-SA 4.0. That covers their code and paper, not this dataset, and we use none
  of their code.

| Dataset | Source | Size / Format | Verified Licence | Role in B0 |
| --- | --- | --- | --- | --- |
| **`dronefreak/RDD2022`** (`test` split, `India` subset) — **used in B0 eval** | https://huggingface.co/datasets/dronefreak/RDD2022 | 5,758 test images (we sample 25 `pothole` + 25 `clean` India frames); JPEG + COCO-style `[x, y, w, h]` bboxes | **CC BY-SA 4.0** (Attribution-ShareAlike 4.0 International) | Held-out 50-image evaluation set (`ml/eval_data/`). Share-alike requires attribution and compatible licensing if redistributed. Never committed to git. |
| **`jaygala24/pothole-detection`** (`Pothole.Dataset.IVCNZ.zip`) | https://github.com/jaygala24/pothole-detection | 1,243 pothole images + YOLO `.txt` labels | **MIT License** (`Copyright (c) 2021 Jay Gala`) | Candidate training/fine-tuning dataset (web-collected, pothole-only — pair with clean road negatives when training). |
| **Chennai local road photos** *(not yet collected)* | Person B (stopped safely; **never** while driving) | Recommended: 25+ pothole + 25+ clean Chennai road photos | Own photos (project team) | Needed before `B6` live dashcam trial to measure real Chennai road performance (glare, speed breakers, shadows, waterlogged potholes, MTC bus angle). |

- **`backend/tests/cup.jpg`**: "Pikolo Espresso Bar" by Rachel Michetti, CC0, from scikit-image.

## Required Citations (if using RDD2022 or `jaygala24/pothole-detection`)

- **RDD2022:** Arya et al., *"RDD2022: A multi-national image dataset for automatic Road Damage Detection"*, arXiv:2209.08538 (2022).
- **jaygala24/pothole-detection:** Chitale et al., *"Pothole Detection and Dimension Estimation System using Deep Learning (YOLO) and Image Processing"*, IVCNZ 2020, doi:10.1109/IVCNZ51579.2020.9290547.
- **RF-DETR:** Robinson et al., *"RF-DETR: Real-Time Detection Transformer"*, ICLR 2026, arXiv:2511.09554.
