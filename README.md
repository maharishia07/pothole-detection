# Pothole detection and road complaint management

Camera frame → pothole detection → GPS → automatic complaint → database → authority dashboard.

## Status

| Part | State |
|---|---|
| Database schema and access rules (`supabase/`) | written, not yet run |
| API and detection pipeline (`backend/`) | written, not yet run |
| Model evaluation (`ml/evaluation/measure.py`) | written, not yet run |
| Authority dashboard (`frontend/`) | not started |
| Android app (`mobile/`) | not started |
| Deployment, monitoring, rollback | container and health checks only |

Payments are left out by decision (27 Dec 2026).

## Model

`ml/weights/rfdetr_small_mixed.int8.onnx` comes from the SaalaiKann project: RF-DETR small, Apache-2.0, fine-tuned on
BharatPotHole and RDD2022 India (CC BY-SA 4.0). Earlier measurements are in `ml/evaluation/reports/mixed`.

**Known weakness:** it flagged 7 of 32 clean Chennai streets at confidence 0.50, so complaints start as *pending* and a
person verifies them. YOLOv8 and YOLO11 ONNX files also work: set `MODEL_PATH`. Ultralytics YOLO is AGPL-3.0.

## Tests

They run in GitHub Actions (`.github/workflows/ci.yml`), against a real Supabase stack.
