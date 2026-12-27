# B0 Evaluation Report

- **Model:** `rfdetr_small_mixed.int8.onnx` (34.52 MB)
- **Embedded ONNX licence metadata:** `not embedded`
- **Dataset:** `dronefreak/RDD2022` (`test` split, licence: `CC BY-SA 4.0`)
- **Images tested:** 50 (25 pothole, 25 clean)
- **Primary confidence threshold:** `0.3`
- **CPU inference time:** mean **1054.6 ms**, median **931.4 ms** (min 909.4 ms, max 1488.0 ms)

## Image-level results (threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Hits (TP — pothole detected) | 20 |
| Misses (FN — pothole missed) | 5 |
| False alarms (FP — clean road flagged) | 1 |
| True negatives (TN — clean road ignored) | 24 |
| Precision | 95.2% |
| Recall | 80.0% |

## Box-level results (IoU >= 0.50, threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Matched boxes (TP) | 20 |
| False-positive boxes (FP) | 10 |
| Missed boxes (FN) | 17 |
| Box precision | 66.7% |
| Box recall | 54.0% |

## Threshold sweep (image-level)

| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 | 20 | 5 | 2 | 23 | 90.9% | 80.0% |
| 0.25 | 20 | 5 | 1 | 24 | 95.2% | 80.0% |
| 0.30 | 20 | 5 | 1 | 24 | 95.2% | 80.0% |
| 0.35 | 19 | 6 | 0 | 25 | 100.0% | 76.0% |
| 0.50 | 15 | 10 | 0 | 25 | 100.0% | 60.0% |

## Per-image outcomes

| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `potholes/India_001225.jpg` | pothole | 1 | 0 | 0.000 | 1426.0 | MISS |
| `potholes/India_001321.jpg` | pothole | 1 | 1 | 0.831 | 1300.7 | HIT |
| `potholes/India_001432.jpg` | pothole | 1 | 1 | 0.888 | 924.3 | HIT |
| `potholes/India_001478.jpg` | pothole | 1 | 0 | 0.000 | 923.7 | MISS |
| `potholes/India_001555.jpg` | pothole | 1 | 1 | 0.889 | 928.8 | HIT |
| `potholes/India_001595.jpg` | pothole | 1 | 0 | 0.000 | 934.4 | MISS |
| `potholes/India_001599.jpg` | pothole | 1 | 1 | 0.303 | 943.9 | HIT |
| `potholes/India_001623.jpg` | pothole | 1 | 1 | 0.818 | 962.0 | HIT |
| `potholes/India_001685.jpg` | pothole | 1 | 0 | 0.000 | 936.7 | MISS |
| `potholes/India_001702.jpg` | pothole | 1 | 1 | 0.895 | 929.2 | HIT |
| `potholes/India_001755.jpg` | pothole | 2 | 1 | 0.810 | 923.4 | HIT |
| `potholes/India_001800.jpg` | pothole | 2 | 2 | 0.853 | 928.1 | HIT |
| `potholes/India_001869.jpg` | pothole | 1 | 1 | 0.692 | 1373.4 | HIT |
| `potholes/India_001936.jpg` | pothole | 1 | 1 | 0.759 | 1410.4 | HIT |
| `potholes/India_002065.jpg` | pothole | 1 | 1 | 0.809 | 1386.1 | HIT |
| `potholes/India_002149.jpg` | pothole | 3 | 1 | 0.498 | 1333.5 | HIT |
| `potholes/India_002210.jpg` | pothole | 1 | 0 | 0.000 | 916.6 | MISS |
| `potholes/India_002378.jpg` | pothole | 1 | 1 | 0.915 | 931.7 | HIT |
| `potholes/India_002396.jpg` | pothole | 7 | 6 | 0.812 | 954.3 | HIT |
| `potholes/India_002590.jpg` | pothole | 1 | 1 | 0.721 | 918.1 | HIT |
| `potholes/India_002666.jpg` | pothole | 1 | 1 | 0.381 | 918.9 | HIT |
| `potholes/India_002697.jpg` | pothole | 1 | 1 | 0.635 | 924.2 | HIT |
| `potholes/India_002780.jpg` | pothole | 3 | 4 | 0.422 | 914.0 | HIT |
| `potholes/India_002817.jpg` | pothole | 1 | 1 | 0.462 | 919.3 | HIT |
| `potholes/India_002835.jpg` | pothole | 1 | 1 | 0.870 | 948.9 | HIT |
| `clean/India_001156.jpg` | clean | 0 | 0 | 0.000 | 943.9 | TRUE_NEG |
| `clean/India_001164.jpg` | clean | 0 | 0 | 0.000 | 1291.9 | TRUE_NEG |
| `clean/India_001166.jpg` | clean | 0 | 0 | 0.000 | 1385.2 | TRUE_NEG |
| `clean/India_001167.jpg` | clean | 0 | 0 | 0.000 | 1408.5 | TRUE_NEG |
| `clean/India_001171.jpg` | clean | 0 | 0 | 0.000 | 1435.6 | TRUE_NEG |
| `clean/India_001182.jpg` | clean | 0 | 0 | 0.000 | 949.9 | TRUE_NEG |
| `clean/India_001185.jpg` | clean | 0 | 0 | 0.000 | 914.8 | TRUE_NEG |
| `clean/India_001211.jpg` | clean | 0 | 0 | 0.000 | 935.2 | TRUE_NEG |
| `clean/India_001245.jpg` | clean | 0 | 0 | 0.000 | 919.7 | TRUE_NEG |
| `clean/India_001252.jpg` | clean | 0 | 0 | 0.000 | 919.8 | TRUE_NEG |
| `clean/India_001259.jpg` | clean | 0 | 0 | 0.000 | 926.7 | TRUE_NEG |
| `clean/India_001264.jpg` | clean | 0 | 0 | 0.000 | 923.4 | TRUE_NEG |
| `clean/India_001268.jpg` | clean | 0 | 0 | 0.000 | 931.0 | TRUE_NEG |
| `clean/India_001306.jpg` | clean | 0 | 0 | 0.000 | 919.1 | TRUE_NEG |
| `clean/India_001313.jpg` | clean | 0 | 1 | 0.322 | 917.4 | FALSE_ALARM |
| `clean/India_001326.jpg` | clean | 0 | 0 | 0.000 | 1054.0 | TRUE_NEG |
| `clean/India_001346.jpg` | clean | 0 | 0 | 0.000 | 1398.8 | TRUE_NEG |
| `clean/India_001348.jpg` | clean | 0 | 0 | 0.000 | 1488.0 | TRUE_NEG |
| `clean/India_001376.jpg` | clean | 0 | 0 | 0.000 | 1419.1 | TRUE_NEG |
| `clean/India_001377.jpg` | clean | 0 | 0 | 0.000 | 1144.0 | TRUE_NEG |
| `clean/India_001378.jpg` | clean | 0 | 0 | 0.000 | 912.0 | TRUE_NEG |
| `clean/India_001384.jpg` | clean | 0 | 0 | 0.000 | 927.9 | TRUE_NEG |
| `clean/India_001389.jpg` | clean | 0 | 0 | 0.000 | 924.9 | TRUE_NEG |
| `clean/India_001394.jpg` | clean | 0 | 0 | 0.000 | 909.4 | TRUE_NEG |
| `clean/India_001396.jpg` | clean | 0 | 0 | 0.216 | 921.6 | TRUE_NEG |
