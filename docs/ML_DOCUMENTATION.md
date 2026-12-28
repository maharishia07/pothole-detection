# Model

**In use:** `ml/weights/rfdetr_small_mixed.int8.onnx`. RF-DETR small, 512 px, one class, 36 MB, runs on a CPU. It comes from
the SaalaiKann project: `dronefreak/rdd2022-rfdetr-small`, fine-tuned on BharatPotHole and the India part of RDD2022.
Licences are in `ml/LICENCES.md`.

## Measured

50 held-out RDD2022 India photos with 37 labelled potholes, confidence 0.5, on a GitHub Actions CPU, 27 Dec 2026
(`ml/evaluation/results/india.md`):

| Precision | Recall | F1 | mAP50 | mAP50-95 | Speed |
|---:|---:|---:|---:|---:|---:|
| 0.78 | 0.49 | 0.60 | 0.55 | 0.27 | 8 pictures/s |

By photo: 18 of 25 with potholes were flagged, and 0 of 25 clean ones.

50 photos are few, so these numbers are rough. What they mean:

- **It misses about half of the labelled potholes in a single picture.** A drive takes several pictures of each one, which
  should help, but that has not been measured on video.
- **It raises false alarms on Chennai streets.** In an earlier test it flagged 7 of 32 clean ones at 0.5. So every complaint
  starts as *pending* until a person verifies it.
- Night, rain and water-filled potholes have not been measured.

What would help most: labelled photos from the roads where it will be used, both with and without potholes.

## Second look

The detector has only seen roads, so a cup or a bag can look like a pothole to it. CLIP (ViT-B/16, MIT, 87 MB) looks at each
detected spot and compares it with the descriptions in `backend/app/ml/second_look_labels.json`. When it gives the pothole
descriptions less than 0.2 (`DOUBT_BELOW`; 0 turns it off), the complaint is still made but marked **doubtful**, with what it
may be instead. Staff decide.

Measured on 28 Dec 2026 on a laptop with the same two model files, detector confidence 0.5:

| Spots marked by the detector | Marked | Still believed |
|---|---:|---:|
| Real potholes (35 photos) | 28 | 26 |
| Random scenes and textures (204 photos) | 7 | 2 |
| Wrong spots on road photos | 9 | 7 |

And by photo: cups 5 marked, 0 believed (80 photos); plastic bags 1 and 0 (40); buckets and bowls 7 and 1 (80).

- The 0.2 was chosen on the photos of the first table, so expect somewhat worse. The cup, bag and bowl photos came later.
- **It does not separate patches, shadows and stains from potholes.** That needs our own labelled road photos.
- It is not the detector's job: a pothole the detector misses stays missed.

### Close-ups on foot

The detector learned from dashboard cameras. Held close to a pothole, or sideways, a phone gives pictures it rarely
recognises. So in *On foot* mode, when it finds nothing, CLIP judges the middle square of the picture and that square enlarged
twice. At 0.6 or more (`CLOSE_UP_SCORE`; 2 turns it off) the picture counts as a pothole. Two pictures are still needed.

Measured on 28 Dec 2026 with 41 web photos of potholes, shown on a simulated screen:

| The phone's picture | Detector at 0.5 | CLIP at 0.5 |
|---|---:|---:|
| Photo fills the width | 22 | 37 (without the enlarged view) |
| Photo fills half the width | 19 | 40 |
| Phone sideways | 5 | 25 (without the enlarged view) |

At 0.6 the photos themselves gave 47 of 50, and no false alarm on 32 Chennai streets, 25 Indian roads, 60 cups and bags, 45
scenes and 45 textures. CI repeats this on a sample at 0.6. In a vehicle it stays off: it finds none of the small, distant
potholes of a dashboard picture. When not even a weak detector box (0.1) shows where the pothole is, its size is
unknown and the severity is *medium*.

The file is fetched by `ml/weights/fetch_second_look.sh`, which checks its checksum. The label vectors are the unit-length
`text_embeds` of `text_model_quantized.onnx` from the same model page, for "a photo of " followed by each name. To change a
description, compute its vector the same way and measure again.

## Measuring again

CI measures the model on every push. By hand:

```
python ml/evaluation/fetch_eval_set.py --out-dir ml/evaluation/eval_data --country India --potholes 25 --clean 25
python ml/evaluation/measure.py --data ml/evaluation/eval_data --out results/india
```

## Using another model

Set `MODEL_PATH` to an ONNX file with its `.meta.json` next to it. RF-DETR and Ultralytics YOLO (v8, 11) exports are
recognised; YOLO support is written but has not been run with a real YOLO file. Ultralytics YOLO is AGPL-3.0, which would
apply to this service. Replace the model only when it measures better on the same photos.

Training: `ml/training/train_mixed_colab.ipynb` (Google Colab GPU), then `export_rfdetr.py`.

## Repair check

The after-repair photo goes through the same model and is compared with the original. The result is `pothole_visible`,
`not_visible` or `inconclusive`. It never says "repaired": a person decides.
