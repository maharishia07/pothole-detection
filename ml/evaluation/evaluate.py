"""Evaluate an ONNX pothole detector on held-out pothole and clean-road images.

Supports:
- End-to-end NMS YOLO ONNX outputs: shape [1, N, 6] as [x1, y1, x2, y2, score, class_id]
- Standard raw YOLO ONNX outputs: shape [1, 4+C, N] or [1, N, 4+C] (with Python NMS)
- RF-DETR exports (outputs named `dets` [1, N, 4] centre-x/centre-y/w/h in 0..1, and `labels` [1, N, C] raw
  scores): plain resize to the model's input size, ImageNet scaling, sigmoid, no NMS. The pothole class id is
  read from the sibling `<name>.meta.json` written by ml/export_rfdetr.py unless --class-id is given.
  The same decoding runs in the browser: web/src/features/dashcam/detectorDecode.ts.

Input directory layout:
  ml/eval_data/
    potholes/  (images containing at least one pothole)
    clean/     (images with no road damage / potholes)
    manifest.json  (optional: adds ground-truth boxes for box-level IoU@0.5 metrics)

Usage:
    python ml/evaluate.py --model ml/models/potholedetect_yolo26n.onnx --data ml/eval_data
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def letterbox(img: Image.Image, target: int = 640) -> tuple[np.ndarray, float, float, float]:
    """Resize preserving aspect ratio with gray (114) padding -> (1, 3, target, target) float32."""
    w, h = img.size
    scale = min(target / w, target / h)
    new_w = int(round(w * scale))
    new_h = int(round(h * scale))
    resized = img.resize((new_w, new_h), Image.Resampling.BILINEAR)

    canvas = Image.new("RGB", (target, target), (114, 114, 114))
    pad_x = (target - new_w) // 2
    pad_y = (target - new_h) // 2
    canvas.paste(resized, (pad_x, pad_y))

    arr = np.asarray(canvas, dtype=np.float32) / 255.0
    chw = np.transpose(arr, (2, 0, 1))[np.newaxis, ...]
    return chw, scale, float(pad_x), float(pad_y)


IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def resize_imagenet(img: Image.Image, target: int) -> np.ndarray:
    """RF-DETR input: plain (stretching) resize, ImageNet scaling -> (1, 3, target, target) float32."""
    arr = np.asarray(img.resize((target, target), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    arr = (arr - IMAGENET_MEAN) / IMAGENET_STD
    return np.transpose(arr, (2, 0, 1))[np.newaxis, ...].astype(np.float32)


def parse_rfdetr(
    dets: np.ndarray, labels: np.ndarray, orig_w: int, orig_h: int, conf_thresh: float, pothole_class_id: int
) -> list[dict]:
    """RF-DETR outputs -> original-pixel xyxy detections (no NMS: DETR gives one box per object)."""
    boxes = np.squeeze(dets, axis=0)
    scores = 1.0 / (1.0 + np.exp(-np.squeeze(labels, axis=0)[:, pothole_class_id]))
    results: list[dict] = []
    for (cx, cy, bw, bh), score in zip(boxes, scores):
        if score < conf_thresh:
            continue
        x1 = float(np.clip((cx - bw / 2) * orig_w, 0, orig_w))
        y1 = float(np.clip((cy - bh / 2) * orig_h, 0, orig_h))
        x2 = float(np.clip((cx + bw / 2) * orig_w, 0, orig_w))
        y2 = float(np.clip((cy + bh / 2) * orig_h, 0, orig_h))
        if x2 > x1 and y2 > y1:
            results.append({"bbox_xyxy": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)], "score": round(float(score), 4)})
    results.sort(key=lambda d: -d["score"])
    return results


def rfdetr_class_id(model_path: Path) -> int:
    """Pothole id from <name>.meta.json beside the model (rfdetr_small_rdd2022.int8.onnx -> rfdetr_small_rdd2022.meta.json)."""
    meta_path = model_path.parent / (model_path.name.split(".")[0] + ".meta.json")
    if not meta_path.exists():
        raise SystemExit(f"RF-DETR model needs --class-id or {meta_path}")
    ids = json.loads(meta_path.read_text(encoding="utf-8")).get("pothole_class_ids") or []
    if len(ids) != 1:
        raise SystemExit(f"Expected one pothole class id in {meta_path}, found {ids}")
    return int(ids[0])


def box_iou_xyxy(a: np.ndarray, b: np.ndarray) -> float:
    x1 = max(float(a[0]), float(b[0]))
    y1 = max(float(a[1]), float(b[1]))
    x2 = min(float(a[2]), float(b[2]))
    y2 = min(float(a[3]), float(b[3]))
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, float(a[2] - a[0])) * max(0.0, float(a[3] - a[1]))
    area_b = max(0.0, float(b[2] - b[0])) * max(0.0, float(b[3] - b[1]))
    denom = area_a + area_b - inter
    return inter / denom if denom > 0.0 else 0.0


def nms_xyxy(boxes: np.ndarray, scores: np.ndarray, iou_thresh: float = 0.45) -> list[int]:
    order = np.argsort(-scores)
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        rest = order[1:]
        if rest.size == 0:
            break
        survivors = [int(j) for j in rest if box_iou_xyxy(boxes[i], boxes[j]) <= iou_thresh]
        order = np.array(survivors, dtype=np.int64)
    return keep


def parse_detections(
    raw: np.ndarray,
    orig_w: int,
    orig_h: int,
    scale: float,
    pad_x: float,
    pad_y: float,
    conf_thresh: float,
    iou_thresh: float,
    pothole_class_id: int = 0,
) -> list[dict]:
    """Convert ONNX output tensor into list of original-pixel xyxy detections."""
    out = np.squeeze(raw, axis=0) if raw.ndim == 3 else raw
    detections: list[tuple[np.ndarray, float]] = []

    if out.ndim == 2 and out.shape[1] == 6:
        # End-to-end NMS format: [x1, y1, x2, y2, score, class_id]
        for row in out:
            score = float(row[4])
            cls_id = int(round(float(row[5])))
            if score >= conf_thresh and cls_id == pothole_class_id:
                detections.append((row[:4].astype(np.float32), score))
    elif out.ndim == 2:
        # Standard raw YOLO format: [4+C, N] or [N, 4+C]
        if out.shape[0] < out.shape[1] and out.shape[0] <= 100:
            out = out.T
        boxes_xywh = out[:, :4]
        class_scores = out[:, 4:]
        if class_scores.shape[1] <= pothole_class_id:
            raise ValueError(f"Requested class {pothole_class_id} not in shape {out.shape}")
        scores = class_scores[:, pothole_class_id]
        mask = scores >= conf_thresh
        boxes_xywh = boxes_xywh[mask]
        scores = scores[mask]
        if boxes_xywh.shape[0] > 0:
            cx, cy, bw, bh = boxes_xywh[:, 0], boxes_xywh[:, 1], boxes_xywh[:, 2], boxes_xywh[:, 3]
            xyxy = np.stack([cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2], axis=1)
            keep = nms_xyxy(xyxy, scores, iou_thresh=iou_thresh)
            for idx in keep:
                detections.append((xyxy[idx].astype(np.float32), float(scores[idx])))
    else:
        raise ValueError(f"Unsupported ONNX output shape: {raw.shape}")

    results: list[dict] = []
    for box, score in detections:
        x1 = float(np.clip((box[0] - pad_x) / scale, 0, orig_w))
        y1 = float(np.clip((box[1] - pad_y) / scale, 0, orig_h))
        x2 = float(np.clip((box[2] - pad_x) / scale, 0, orig_w))
        y2 = float(np.clip((box[3] - pad_y) / scale, 0, orig_h))
        if x2 > x1 and y2 > y1:
            results.append({"bbox_xyxy": [round(x1, 1), round(y1, 1), round(x2, 1), round(y2, 1)], "score": round(score, 4)})
    results.sort(key=lambda d: -d["score"])
    return results


def load_eval_items(data_dir: Path) -> tuple[list[dict], dict | None]:
    manifest_path = data_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        items = []
        for entry in manifest["images"]:
            path = data_dir / entry["file"]
            if path.exists():
                items.append(
                    {
                        "rel": entry["file"],
                        "path": path,
                        "label": entry["label"],
                        "gt_bboxes_xywh": entry.get("pothole_bboxes_xywh", []),
                    }
                )
        return items, manifest

    items = []
    for label, folder in (("pothole", "potholes"), ("clean", "clean")):
        d = data_dir / folder
        if not d.exists():
            continue
        for p in sorted(d.iterdir()):
            if p.suffix.lower() in IMAGE_EXTS:
                items.append({"rel": f"{folder}/{p.name}", "path": p, "label": label, "gt_bboxes_xywh": []})
    return items, None


def compute_metrics(records: list[dict], conf_thresh: float, match_iou: float = 0.5) -> dict:
    hits = misses = false_alarms = true_negatives = 0
    box_tp = box_fp = box_fn = 0
    has_gt_boxes = any(bool(r["gt_bboxes_xywh"]) for r in records)

    for r in records:
        preds = [d for d in r["all_detections"] if d["score"] >= conf_thresh]
        predicted_pothole = len(preds) > 0
        if r["label"] == "pothole":
            if predicted_pothole:
                hits += 1
            else:
                misses += 1
        else:
            if predicted_pothole:
                false_alarms += 1
            else:
                true_negatives += 1

        if has_gt_boxes:
            gt_xyxy = [
                np.array([x, y, x + w, y + h], dtype=np.float32)
                for x, y, w, h in r["gt_bboxes_xywh"]
            ]
            matched_gt: set[int] = set()
            for pred in preds:
                pbox = np.array(pred["bbox_xyxy"], dtype=np.float32)
                best_iou = 0.0
                best_idx = -1
                for gi, gbox in enumerate(gt_xyxy):
                    if gi in matched_gt:
                        continue
                    iou = box_iou_xyxy(pbox, gbox)
                    if iou > best_iou:
                        best_iou = iou
                        best_idx = gi
                if best_idx >= 0 and best_iou >= match_iou:
                    matched_gt.add(best_idx)
                    box_tp += 1
                else:
                    box_fp += 1
            box_fn += len(gt_xyxy) - len(matched_gt)

    precision = hits / (hits + false_alarms) if (hits + false_alarms) > 0 else 0.0
    recall = hits / (hits + misses) if (hits + misses) > 0 else 0.0
    result = {
        "conf_threshold": conf_thresh,
        "image_level": {
            "hits_tp": hits,
            "misses_fn": misses,
            "false_alarms_fp": false_alarms,
            "true_negatives_tn": true_negatives,
            "precision": round(precision, 4),
            "recall": round(recall, 4),
        },
    }
    if has_gt_boxes:
        bp = box_tp / (box_tp + box_fp) if (box_tp + box_fp) > 0 else 0.0
        br = box_tp / (box_tp + box_fn) if (box_tp + box_fn) > 0 else 0.0
        result["box_level_iou50"] = {
            "tp": box_tp,
            "fp": box_fp,
            "fn": box_fn,
            "precision": round(bp, 4),
            "recall": round(br, 4),
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate ONNX pothole model on held-out images.")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--data", type=Path, default=Path("ml/eval_data"))
    parser.add_argument("--conf", type=float, default=0.25, help="Primary confidence threshold.")
    parser.add_argument("--min-conf", type=float, default=0.10, help="Floor saved per image for sweeps.")
    parser.add_argument("--iou", type=float, default=0.45, help="NMS IoU threshold (raw YOLO outputs).")
    parser.add_argument("--imgsz", type=int, default=None, help="Default: the model's input size, else 640.")
    parser.add_argument("--class-id", type=int, default=None, help="Default: 0 (YOLO) or the meta.json id (RF-DETR).")
    parser.add_argument("--out-json", type=Path, default=Path("ml/eval_results.json"))
    parser.add_argument("--out-md", type=Path, default=Path("ml/eval_report.md"))
    args = parser.parse_args()

    items, manifest = load_eval_items(args.data)
    if not items:
        raise SystemExit(f"No evaluation images found in {args.data}")

    session = ort.InferenceSession(str(args.model), providers=["CPUExecutionProvider"])
    input_name = session.get_inputs()[0].name
    meta = session.get_modelmeta()
    output_names = [o.name for o in session.get_outputs()]
    is_rfdetr = "dets" in output_names and "labels" in output_names
    declared = session.get_inputs()[0].shape[2]
    imgsz = args.imgsz or (declared if isinstance(declared, int) and declared > 0 else 640)
    class_id = args.class_id if args.class_id is not None else (rfdetr_class_id(args.model) if is_rfdetr else 0)
    print(f"format={'rfdetr' if is_rfdetr else 'yolo'} input={imgsz} pothole_class_id={class_id}")

    latencies_ms: list[float] = []
    records: list[dict] = []

    for item in items:
        with Image.open(item["path"]) as im:
            rgb = im.convert("RGB")
            orig_w, orig_h = rgb.size
            if is_rfdetr:
                inp = resize_imagenet(rgb, imgsz)
            else:
                inp, scale, pad_x, pad_y = letterbox(rgb, target=imgsz)

        t0 = time.perf_counter()
        outs = dict(zip(output_names, session.run(None, {input_name: inp})))
        dt_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(dt_ms)

        if is_rfdetr:
            dets = parse_rfdetr(
                outs["dets"], outs["labels"], orig_w, orig_h, conf_thresh=args.min_conf, pothole_class_id=class_id
            )
        else:
            dets = parse_detections(
                outs[output_names[0]],
                orig_w=orig_w,
                orig_h=orig_h,
                scale=scale,
                pad_x=pad_x,
                pad_y=pad_y,
                conf_thresh=args.min_conf,
                iou_thresh=args.iou,
                pothole_class_id=class_id,
            )
        records.append(
            {
                "file": item["rel"],
                "label": item["label"],
                "size": [orig_w, orig_h],
                "latency_ms": round(dt_ms, 1),
                "gt_bboxes_xywh": item["gt_bboxes_xywh"],
                "all_detections": dets,
            }
        )

    primary = compute_metrics(records, args.conf)
    sweep_thresholds = sorted({0.15, 0.25, 0.35, 0.50, args.conf})
    sweep = [compute_metrics(records, t) for t in sweep_thresholds]

    summary = {
        "model": args.model.name,
        "model_size_mb": round(args.model.stat().st_size / (1024 * 1024), 2),
        "model_meta_license": meta.custom_metadata_map.get("license", "not embedded"),
        "model_meta_description": meta.custom_metadata_map.get("description", ""),
        "dataset": manifest["dataset"] if manifest else str(args.data),
        "dataset_split": manifest["split"] if manifest else "custom",
        "dataset_licence": manifest["licence"] if manifest else "verify manually",
        "total_images": len(records),
        "pothole_images": sum(1 for r in records if r["label"] == "pothole"),
        "clean_images": sum(1 for r in records if r["label"] == "clean"),
        "cpu_latency_ms": {
            "mean": round(statistics.mean(latencies_ms), 1),
            "median": round(statistics.median(latencies_ms), 1),
            "min": round(min(latencies_ms), 1),
            "max": round(max(latencies_ms), 1),
        },
        "primary_metrics": primary,
        "threshold_sweep": sweep,
        "images": [
            {
                "file": r["file"],
                "label": r["label"],
                "latency_ms": r["latency_ms"],
                "gt_box_count": len(r["gt_bboxes_xywh"]),
                "pred_count_at_conf": sum(1 for d in r["all_detections"] if d["score"] >= args.conf),
                "max_score": r["all_detections"][0]["score"] if r["all_detections"] else 0.0,
                "outcome": (
                    "HIT" if r["label"] == "pothole" and any(d["score"] >= args.conf for d in r["all_detections"])
                    else "MISS" if r["label"] == "pothole"
                    else "FALSE_ALARM" if any(d["score"] >= args.conf for d in r["all_detections"])
                    else "TRUE_NEG"
                ),
            }
            for r in records
        ],
    }

    args.out_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    il = primary["image_level"]
    lines = [
        "# B0 Evaluation Report",
        "",
        f"- **Model:** `{summary['model']}` ({summary['model_size_mb']} MB)",
        f"- **Embedded ONNX licence metadata:** `{summary['model_meta_license']}`",
        f"- **Dataset:** `{summary['dataset']}` (`{summary['dataset_split']}` split, licence: `{summary['dataset_licence']}`)",
        f"- **Images tested:** {summary['total_images']} ({summary['pothole_images']} pothole, {summary['clean_images']} clean)",
        f"- **Primary confidence threshold:** `{args.conf}`",
        f"- **CPU inference time:** mean **{summary['cpu_latency_ms']['mean']} ms**, median **{summary['cpu_latency_ms']['median']} ms** (min {summary['cpu_latency_ms']['min']} ms, max {summary['cpu_latency_ms']['max']} ms)",
        "",
        f"## Image-level results (threshold = {args.conf})",
        "",
        "| Metric | Count / Value |",
        "| --- | ---: |",
        f"| Hits (TP — pothole detected) | {il['hits_tp']} |",
        f"| Misses (FN — pothole missed) | {il['misses_fn']} |",
        f"| False alarms (FP — clean road flagged) | {il['false_alarms_fp']} |",
        f"| True negatives (TN — clean road ignored) | {il['true_negatives_tn']} |",
        f"| Precision | {il['precision'] * 100:.1f}% |",
        f"| Recall | {il['recall'] * 100:.1f}% |",
    ]
    if "box_level_iou50" in primary:
        bl = primary["box_level_iou50"]
        lines += [
            "",
            f"## Box-level results (IoU >= 0.50, threshold = {args.conf})",
            "",
            "| Metric | Count / Value |",
            "| --- | ---: |",
            f"| Matched boxes (TP) | {bl['tp']} |",
            f"| False-positive boxes (FP) | {bl['fp']} |",
            f"| Missed boxes (FN) | {bl['fn']} |",
            f"| Box precision | {bl['precision'] * 100:.1f}% |",
            f"| Box recall | {bl['recall'] * 100:.1f}% |",
        ]

    lines += [
        "",
        "## Threshold sweep (image-level)",
        "",
        "| Conf | Hits (TP) | Misses (FN) | False alarms (FP) | TN | Precision | Recall |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in sweep:
        sil = s["image_level"]
        lines.append(
            f"| {s['conf_threshold']:.2f} | {sil['hits_tp']} | {sil['misses_fn']} | "
            f"{sil['false_alarms_fp']} | {sil['true_negatives_tn']} | "
            f"{sil['precision'] * 100:.1f}% | {sil['recall'] * 100:.1f}% |"
        )

    lines += [
        "",
        "## Per-image outcomes",
        "",
        "| File | Ground truth | GT boxes | Preds @ conf | Max score | Latency (ms) | Outcome |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in summary["images"]:
        lines.append(
            f"| `{row['file']}` | {row['label']} | {row['gt_box_count']} | "
            f"{row['pred_count_at_conf']} | {row['max_score']:.3f} | {row['latency_ms']:.1f} | {row['outcome']} |"
        )

    args.out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"Evaluated {summary['total_images']} images at conf={args.conf}: "
        f"hits={il['hits_tp']}, misses={il['misses_fn']}, "
        f"false_alarms={il['false_alarms_fp']}, tn={il['true_negatives_tn']} "
        f"(mean {summary['cpu_latency_ms']['mean']} ms/image)"
    )
    print(f"Wrote {args.out_md} and {args.out_json}")


if __name__ == "__main__":
    main()
