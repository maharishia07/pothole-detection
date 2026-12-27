# B0 Evaluation Report

- **Model:** `rfdetr_small_rdd2022.int8.onnx` (34.51 MB)
- **Embedded ONNX licence metadata:** `not embedded`
- **Dataset:** `dronefreak/RDD2022` (`test` split, licence: `CC BY-SA 4.0`)
- **Images tested:** 50 (25 pothole, 25 clean)
- **Primary confidence threshold:** `0.3`
- **CPU inference time:** mean **829.3 ms**, median **769.7 ms** (min 721.5 ms, max 1019.3 ms)

## Image-level results (threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Hits (TP — pothole detected) | 15 |
| Misses (FN — pothole missed) | 10 |
| False alarms (FP — clean road flagged) | 1 |
| True negatives (TN — clean road ignored) | 24 |
| Precision | 93.8% |
| Recall | 60.0% |

## Box-level results (IoU >= 0.50, threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Matched boxes (TP) | 17 |
| False-positive boxes (FP) | 9 |
| Missed boxes (FN) | 20 |
| Box precision | 65.4% |
| Box recall | 46.0% |

## Threshold sweep (image-level)

| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 | 17 | 8 | 5 | 20 | 77.3% | 68.0% |
| 0.25 | 15 | 10 | 2 | 23 | 88.2% | 60.0% |
| 0.30 | 15 | 10 | 1 | 24 | 93.8% | 60.0% |
| 0.35 | 13 | 12 | 1 | 24 | 92.9% | 52.0% |
| 0.50 | 11 | 14 | 0 | 25 | 100.0% | 44.0% |

## Per-image outcomes

| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `potholes/India_001225.jpg` | pothole | 1 | 0 | 0.000 | 813.6 | MISS |
| `potholes/India_001321.jpg` | pothole | 1 | 1 | 0.405 | 789.8 | HIT |
| `potholes/India_001432.jpg` | pothole | 1 | 1 | 0.811 | 838.1 | HIT |
| `potholes/India_001478.jpg` | pothole | 1 | 0 | 0.000 | 960.5 | MISS |
| `potholes/India_001555.jpg` | pothole | 1 | 1 | 0.856 | 956.9 | HIT |
| `potholes/India_001595.jpg` | pothole | 1 | 0 | 0.000 | 976.2 | MISS |
| `potholes/India_001599.jpg` | pothole | 1 | 0 | 0.000 | 945.0 | MISS |
| `potholes/India_001623.jpg` | pothole | 1 | 1 | 0.653 | 943.3 | HIT |
| `potholes/India_001685.jpg` | pothole | 1 | 0 | 0.000 | 982.3 | MISS |
| `potholes/India_001702.jpg` | pothole | 1 | 1 | 0.639 | 781.0 | HIT |
| `potholes/India_001755.jpg` | pothole | 2 | 0 | 0.135 | 766.8 | MISS |
| `potholes/India_001800.jpg` | pothole | 2 | 2 | 0.653 | 745.1 | HIT |
| `potholes/India_001869.jpg` | pothole | 1 | 0 | 0.000 | 737.4 | MISS |
| `potholes/India_001936.jpg` | pothole | 1 | 1 | 0.759 | 762.5 | HIT |
| `potholes/India_002065.jpg` | pothole | 1 | 3 | 0.495 | 748.4 | HIT |
| `potholes/India_002149.jpg` | pothole | 3 | 1 | 0.555 | 751.0 | HIT |
| `potholes/India_002210.jpg` | pothole | 1 | 0 | 0.000 | 759.6 | MISS |
| `potholes/India_002378.jpg` | pothole | 1 | 1 | 0.872 | 800.3 | HIT |
| `potholes/India_002396.jpg` | pothole | 7 | 5 | 0.709 | 758.1 | HIT |
| `potholes/India_002590.jpg` | pothole | 1 | 0 | 0.244 | 748.9 | MISS |
| `potholes/India_002666.jpg` | pothole | 1 | 0 | 0.200 | 721.5 | MISS |
| `potholes/India_002697.jpg` | pothole | 1 | 1 | 0.340 | 772.6 | HIT |
| `potholes/India_002780.jpg` | pothole | 3 | 4 | 0.504 | 962.5 | HIT |
| `potholes/India_002817.jpg` | pothole | 1 | 1 | 0.302 | 970.1 | HIT |
| `potholes/India_002835.jpg` | pothole | 1 | 1 | 0.780 | 974.1 | HIT |
| `clean/India_001156.jpg` | clean | 0 | 0 | 0.000 | 945.9 | TRUE_NEG |
| `clean/India_001164.jpg` | clean | 0 | 0 | 0.000 | 932.7 | TRUE_NEG |
| `clean/India_001166.jpg` | clean | 0 | 0 | 0.219 | 1019.3 | TRUE_NEG |
| `clean/India_001167.jpg` | clean | 0 | 0 | 0.000 | 746.1 | TRUE_NEG |
| `clean/India_001171.jpg` | clean | 0 | 0 | 0.000 | 726.8 | TRUE_NEG |
| `clean/India_001182.jpg` | clean | 0 | 0 | 0.000 | 750.3 | TRUE_NEG |
| `clean/India_001185.jpg` | clean | 0 | 0 | 0.000 | 755.5 | TRUE_NEG |
| `clean/India_001211.jpg` | clean | 0 | 0 | 0.291 | 750.2 | TRUE_NEG |
| `clean/India_001245.jpg` | clean | 0 | 0 | 0.000 | 736.8 | TRUE_NEG |
| `clean/India_001252.jpg` | clean | 0 | 0 | 0.000 | 721.6 | TRUE_NEG |
| `clean/India_001259.jpg` | clean | 0 | 0 | 0.000 | 730.2 | TRUE_NEG |
| `clean/India_001264.jpg` | clean | 0 | 0 | 0.000 | 739.1 | TRUE_NEG |
| `clean/India_001268.jpg` | clean | 0 | 0 | 0.000 | 723.7 | TRUE_NEG |
| `clean/India_001306.jpg` | clean | 0 | 0 | 0.000 | 736.5 | TRUE_NEG |
| `clean/India_001313.jpg` | clean | 0 | 0 | 0.152 | 726.5 | TRUE_NEG |
| `clean/India_001326.jpg` | clean | 0 | 0 | 0.000 | 723.8 | TRUE_NEG |
| `clean/India_001346.jpg` | clean | 0 | 0 | 0.176 | 915.5 | TRUE_NEG |
| `clean/India_001348.jpg` | clean | 0 | 0 | 0.000 | 938.9 | TRUE_NEG |
| `clean/India_001376.jpg` | clean | 0 | 0 | 0.000 | 987.7 | TRUE_NEG |
| `clean/India_001377.jpg` | clean | 0 | 0 | 0.000 | 975.8 | TRUE_NEG |
| `clean/India_001378.jpg` | clean | 0 | 0 | 0.000 | 925.1 | TRUE_NEG |
| `clean/India_001384.jpg` | clean | 0 | 0 | 0.000 | 973.2 | TRUE_NEG |
| `clean/India_001389.jpg` | clean | 0 | 1 | 0.381 | 850.6 | FALSE_ALARM |
| `clean/India_001394.jpg` | clean | 0 | 0 | 0.000 | 725.4 | TRUE_NEG |
| `clean/India_001396.jpg` | clean | 0 | 0 | 0.000 | 743.2 | TRUE_NEG |
