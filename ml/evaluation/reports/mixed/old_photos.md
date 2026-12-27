# B0 Evaluation Report

- **Model:** `rfdetr_small_rdd2022.int8.onnx` (34.51 MB)
- **Embedded ONNX licence metadata:** `not embedded`
- **Dataset:** `eval/india_pothole_photos` (`custom` split, licence: `verify manually`)
- **Images tested:** 10 (10 pothole, 0 clean)
- **Primary confidence threshold:** `0.3`
- **CPU inference time:** mean **727.9 ms**, median **717.2 ms** (min 705.3 ms, max 799.3 ms)

## Image-level results (threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Hits (TP — pothole detected) | 0 |
| Misses (FN — pothole missed) | 10 |
| False alarms (FP — clean road flagged) | 0 |
| True negatives (TN — clean road ignored) | 0 |
| Precision | 0.0% |
| Recall | 0.0% |

## Threshold sweep (image-level)

| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 | 0 | 10 | 0 | 0 | 0.0% | 0.0% |
| 0.25 | 0 | 10 | 0 | 0 | 0.0% | 0.0% |
| 0.30 | 0 | 10 | 0 | 0 | 0.0% | 0.0% |
| 0.35 | 0 | 10 | 0 | 0 | 0.0% | 0.0% |
| 0.50 | 0 | 10 | 0 | 0 | 0.0% | 0.0% |

## Per-image outcomes

| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `potholes/Broken_Roads_in_India_s_Capital_New_Delhi.jpg` | pothole | 0 | 0 | 0.000 | 799.3 | MISS |
| `potholes/Driving_through_potholes.jpg` | pothole | 0 | 0 | 0.000 | 769.6 | MISS |
| `potholes/Potholed_road_outside_Kolkata_Airport.jpg` | pothole | 0 | 0 | 0.000 | 715.8 | MISS |
| `potholes/Potholes_1_November_2026_.jpg` | pothole | 0 | 0 | 0.000 | 707.6 | MISS |
| `potholes/Potholes_in_Bengaluru_road.jpg` | pothole | 0 | 0 | 0.000 | 712.7 | MISS |
| `potholes/Potholes_on_road.jpg` | pothole | 0 | 0 | 0.000 | 705.3 | MISS |
| `potholes/Roads_deformed_T_munnekollala_Bengaluru.jpg` | pothole | 0 | 0 | 0.000 | 718.5 | MISS |
| `potholes/Roads_deformed_T_munnekollala_Bengaluru_2.jpg` | pothole | 0 | 0 | 0.000 | 705.7 | MISS |
| `potholes/Roads_in_Bihar_have_potholes.jpg` | pothole | 0 | 0 | 0.000 | 720.9 | MISS |
| `potholes/Volunteers_fixing_potholes.jpg` | pothole | 0 | 0 | 0.112 | 723.6 | MISS |
