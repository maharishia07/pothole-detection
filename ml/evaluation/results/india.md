# rfdetr_small_mixed.int8 on dronefreak/RDD2022

50 images, 37 labelled potholes, confidence 0.5, CPUExecutionProvider, 2026-12-27T09:37:39+00:00.

| Measure | Value |
|---|---:|
| precision | 0.7826 |
| recall | 0.4865 |
| f1 | 0.6 |
| map50 | 0.5469 |
| map50_95 | 0.2702 |
| fps | 8.19 |
| median inference | 120.9 ms |

Confusion matrix, by image:

| | Flagged | Not flagged |
|---|---:|---:|
| Has a pothole | 18 | 7 |
| Clean road | 0 | 25 |
