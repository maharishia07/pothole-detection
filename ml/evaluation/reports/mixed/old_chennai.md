# B0 Evaluation Report

- **Model:** `rfdetr_small_rdd2022.int8.onnx` (34.51 MB)
- **Embedded ONNX licence metadata:** `not embedded`
- **Dataset:** `eval/chennai_roads` (`custom` split, licence: `verify manually`)
- **Images tested:** 32 (0 pothole, 32 clean)
- **Primary confidence threshold:** `0.3`
- **CPU inference time:** mean **823.7 ms**, median **764.6 ms** (min 707.6 ms, max 973.4 ms)

## Image-level results (threshold = 0.3)

| Metric | Count / Value |
| --- | ---: |
| Hits (TP — pothole detected) | 0 |
| Misses (FN — pothole missed) | 0 |
| False alarms (FP — clean road flagged) | 1 |
| True negatives (TN — clean road ignored) | 31 |
| Precision | 0.0% |
| Recall | 0.0% |

## Threshold sweep (image-level)

| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0.15 | 0 | 0 | 1 | 31 | 0.0% | 0.0% |
| 0.25 | 0 | 0 | 1 | 31 | 0.0% | 0.0% |
| 0.30 | 0 | 0 | 1 | 31 | 0.0% | 0.0% |
| 0.35 | 0 | 0 | 1 | 31 | 0.0% | 0.0% |
| 0.50 | 0 | 0 | 1 | 31 | 0.0% | 0.0% |

## Per-image outcomes

| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_01.jpg` | clean | 0 | 0 | 0.000 | 751.5 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_02.jpg` | clean | 0 | 0 | 0.000 | 756.8 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_03.jpg` | clean | 0 | 0 | 0.000 | 730.2 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_04.jpg` | clean | 0 | 0 | 0.000 | 733.5 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_05.jpg` | clean | 0 | 0 | 0.000 | 730.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_06.jpg` | clean | 0 | 0 | 0.000 | 926.0 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_07.jpg` | clean | 0 | 0 | 0.000 | 961.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_08.jpg` | clean | 0 | 0 | 0.000 | 949.4 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_09.jpg` | clean | 0 | 0 | 0.000 | 947.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_10.jpg` | clean | 0 | 0 | 0.000 | 938.8 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_11.jpg` | clean | 0 | 0 | 0.000 | 955.1 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_12.jpg` | clean | 0 | 0 | 0.000 | 826.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_13.jpg` | clean | 0 | 0 | 0.000 | 790.2 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_14.jpg` | clean | 0 | 0 | 0.000 | 737.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_15.jpg` | clean | 0 | 1 | 0.671 | 741.9 | FALSE_ALARM |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_16.jpg` | clean | 0 | 0 | 0.000 | 737.0 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_17.jpg` | clean | 0 | 0 | 0.000 | 728.5 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_18.jpg` | clean | 0 | 0 | 0.000 | 723.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_19.jpg` | clean | 0 | 0 | 0.000 | 707.6 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_20.jpg` | clean | 0 | 0 | 0.000 | 718.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_21.jpg` | clean | 0 | 0 | 0.000 | 772.5 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_22.jpg` | clean | 0 | 0 | 0.000 | 744.0 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_23.jpg` | clean | 0 | 0 | 0.000 | 745.7 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_24.jpg` | clean | 0 | 0 | 0.000 | 738.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_25.jpg` | clean | 0 | 0 | 0.000 | 868.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_26.jpg` | clean | 0 | 0 | 0.000 | 944.3 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_27.jpg` | clean | 0 | 0 | 0.000 | 966.7 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_28.jpg` | clean | 0 | 0 | 0.000 | 973.4 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_29.jpg` | clean | 0 | 0 | 0.000 | 934.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_30.jpg` | clean | 0 | 0 | 0.000 | 968.8 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_31.jpg` | clean | 0 | 0 | 0.000 | 876.9 | TRUE_NEG |
| `clean/Roads_in_Chennai_city_Tamil_Nadu_32.jpg` | clean | 0 | 0 | 0.000 | 731.1 | TRUE_NEG |
