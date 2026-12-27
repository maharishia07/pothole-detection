# B0 Evaluation Report

- **Model:** `rfdetr_small_mixed.int8.onnx` (34.52 MB)
- **Embedded ONNX licence metadata:** `not embedded`
- **Dataset:** `eval/chennai_roads` (`custom` split, licence: `verify manually`)
- **Images tested:** 32 (0 pothole, 32 clean)
- **Primary confidence threshold:** `0.3`
- **CPU inference time:** mean **1072.9 ms**, median **950.3 ms** (min 916.4 ms, max 1505.7 ms)

## Image-level results (threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Hits (TP — pothole detected) | 0 |
| Misses (FN — pothole missed) | 0 |
| False alarms (FP — clean road flagged) | 11 |
| True negatives (TN — clean road ignored) | 21 |
| Precision | 0.0% |
| Recall | 0.0% |

## Threshold sweep (image-level)

| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 | 0 | 0 | 16 | 16 | 0.0% | 0.0% |
| 0.25 | 0 | 0 | 12 | 20 | 0.0% | 0.0% |
| 0.30 | 0 | 0 | 11 | 21 | 0.0% | 0.0% |
| 0.35 | 0 | 0 | 11 | 21 | 0.0% | 0.0% |
| 0.50 | 0 | 0 | 7 | 25 | 0.0% | 0.0% |

## Per-image outcomes

| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_01.jpg` | clean | 0 | 0 | 0.000 | 1160.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_02.jpg` | clean | 0 | 1 | 0.416 | 1105.0 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_03.jpg` | clean | 0 | 1 | 0.411 | 931.4 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_04.jpg` | clean | 0 | 1 | 0.400 | 934.0 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_05.jpg` | clean | 0 | 0 | 0.259 | 927.8 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_06.jpg` | clean | 0 | 2 | 0.514 | 945.8 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_07.jpg` | clean | 0 | 1 | 0.608 | 948.7 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_08.jpg` | clean | 0 | 0 | 0.000 | 937.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_09.jpg` | clean | 0 | 0 | 0.000 | 1478.0 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_10.jpg` | clean | 0 | 0 | 0.000 | 1505.7 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_11.jpg` | clean | 0 | 0 | 0.000 | 1417.4 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_12.jpg` | clean | 0 | 0 | 0.000 | 1338.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_13.jpg` | clean | 0 | 0 | 0.000 | 979.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_14.jpg` | clean | 0 | 1 | 0.740 | 951.6 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_15.jpg` | clean | 0 | 1 | 0.751 | 941.2 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_16.jpg` | clean | 0 | 0 | 0.000 | 939.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_17.jpg` | clean | 0 | 0 | 0.000 | 916.4 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_18.jpg` | clean | 0 | 0 | 0.000 | 934.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_19.jpg` | clean | 0 | 0 | 0.000 | 958.5 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_20.jpg` | clean | 0 | 0 | 0.000 | 945.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_21.jpg` | clean | 0 | 0 | 0.000 | 950.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_22.jpg` | clean | 0 | 0 | 0.000 | 959.7 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_23.jpg` | clean | 0 | 1 | 0.421 | 1464.2 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_24.jpg` | clean | 0 | 0 | 0.249 | 1447.4 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_25.jpg` | clean | 0 | 2 | 0.600 | 1419.3 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_26.jpg` | clean | 0 | 0 | 0.000 | 1262.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_27.jpg` | clean | 0 | 0 | 0.155 | 950.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_28.jpg` | clean | 0 | 0 | 0.170 | 947.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_29.jpg` | clean | 0 | 0 | 0.162 | 950.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_30.jpg` | clean | 0 | 0 | 0.000 | 934.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_31.jpg` | clean | 0 | 2 | 0.573 | 921.9 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_32.jpg` | clean | 0 | 3 | 0.782 | 925.5 | FALSE_ALARM |
