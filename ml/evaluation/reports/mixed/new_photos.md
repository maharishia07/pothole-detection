# B0 Evaluation Report

- **Model:** `rfdetr_small_mixed.int8.onnx` (34.52 MB)
- **Embedded ONNX licence metadata:** `not embedded`
- **Dataset:** `eval/india_pothole_photos` (`custom` split, licence: `verify manually`)
- **Images tested:** 10 (10 pothole, 0 clean)
- **Primary confidence threshold:** `0.3`
- **CPU inference time:** mean **1147.6 ms**, median **1028.9 ms** (min 941.8 ms, max 1528.2 ms)

## Image-level results (threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Hits (TP — pothole detected) | 6 |
| Misses (FN — pothole missed) | 4 |
| False alarms (FP — clean road flagged) | 0 |
| True negatives (TN — clean road ignored) | 0 |
| Precision | 100.0% |
| Recall | 60.0% |

## Threshold sweep (image-level)

| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 | 6 | 4 | 0 | 0 | 100.0% | 60.0% |
| 0.25 | 6 | 4 | 0 | 0 | 100.0% | 60.0% |
| 0.30 | 6 | 4 | 0 | 0 | 100.0% | 60.0% |
| 0.35 | 6 | 4 | 0 | 0 | 100.0% | 60.0% |
| 0.50 | 5 | 5 | 0 | 0 | 100.0% | 50.0% |

## Per-image outcomes

| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `potholes/Broken_Roads_in_India_s_Capital_New_Delhi.jpg` | pothole | 0 | 0 | 0.000 | 985.0 | MISS |
| `potholes/Driving_through_potholes.jpg` | pothole | 0 | 1 | 0.580 | 964.2 | HIT |
| `potholes/Potholed_road_outside_Kolkata_Airport.jpg` | pothole | 0 | 3 | 0.851 | 1057.8 | HIT |
| `potholes/Potholes_1_November_2026_.jpg` | pothole | 0 | 4 | 0.599 | 1444.8 | HIT |
| `potholes/Potholes_in_Bengaluru_road.jpg` | pothole | 0 | 0 | 0.000 | 1528.2 | MISS |
| `potholes/Potholes_on_road.jpg` | pothole | 0 | 3 | 0.604 | 1409.9 | HIT |
| `potholes/Roads_deformed_T_munnekollala_Bengaluru.jpg` | pothole | 0 | 3 | 0.705 | 1167.1 | HIT |
| `potholes/Roads_deformed_T_munnekollala_Bengaluru_2.jpg` | pothole | 0 | 3 | 0.493 | 1000.0 | HIT |
| `potholes/Roads_in_Bihar_have_potholes.jpg` | pothole | 0 | 0 | 0.000 | 977.2 | MISS |
| `potholes/Volunteers_fixing_potholes.jpg` | pothole | 0 | 0 | 0.000 | 941.8 | MISS |
