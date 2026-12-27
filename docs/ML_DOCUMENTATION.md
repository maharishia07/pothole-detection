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
