"""Measure the detector that ships: precision, recall, F1, mAP50, mAP50-95, confusion matrix, speed.

Uses the application's own OnnxDetector, so the numbers describe what users get.

    python ml/evaluation/measure.py --data ml/evaluation/eval_data --out ml/evaluation/results/india

`--data` holds a manifest.json as written by fetch_eval_set.py or make_yolo_manifest.py.
"""

import argparse
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import Settings  # noqa: E402
from app.ml.detector import OnnxDetector  # noqa: E402
from app.ml.tracking import iou  # noqa: E402

THRESHOLDS = [round(0.5 + 0.05 * i, 2) for i in range(10)]


def match(predictions: list, truths: list, min_iou: float) -> list[bool]:
    """For each prediction, best first: does it hit a pothole no better prediction already hit?"""
    free, hits = set(range(len(truths))), []
    for box, _ in predictions:
        best = max(free, key=lambda i: iou(box, truths[i]), default=None)
        hit = best is not None and iou(box, truths[best]) >= min_iou
        if hit:
            free.remove(best)
        hits.append(hit)
    return hits


def average_precision(images: list[tuple[list, list]], min_iou: float) -> float:
    total = sum(len(t) for _, t in images)
    scored = [(p[1], hit) for preds, truths in images for p, hit in zip(preds, match(preds, truths, min_iou), strict=True)]
    if not total or not scored:
        return 0.0
    hits = np.array([h for _, h in sorted(scored, key=lambda s: -s[0])], dtype=float)
    recall, precision = np.cumsum(hits) / total, np.cumsum(hits) / np.arange(1, len(hits) + 1)
    envelope = np.maximum.accumulate(precision[::-1])[::-1]
    # 101-point interpolation, as in COCO
    return float(np.mean([envelope[np.searchsorted(recall, r)] if r <= recall[-1] else 0 for r in np.linspace(0, 1, 101)]))


def ratio(a: float, b: float) -> float | None:
    return round(a / b, 4) if b else None


def main() -> None:
    settings = Settings(_env_file=None)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=settings.model_path)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--conf", type=float, default=settings.confidence_threshold)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    manifest = json.loads((args.data / "manifest.json").read_text(encoding="utf-8"))
    detector = OnnxDetector(args.model, args.conf, settings.nms_iou)
    images, times, frames = [], [], [e for e in manifest["images"] if (args.data / e["file"]).exists()]
    if not frames:
        raise SystemExit("No images found.")
    detector.detect(np.zeros((512, 512, 3), dtype=np.uint8))  # warm-up, not timed
    for entry in frames:
        with Image.open(args.data / entry["file"]) as opened:
            picture = np.asarray(opened.convert("RGB"))
        h, w = picture.shape[:2]
        start = time.perf_counter()
        found = detector.detect(picture, 0.01)
        times.append((time.perf_counter() - start) * 1000)
        truths = [(x / w, y / h, (x + bw) / w, (y + bh) / h) for x, y, bw, bh in entry.get("pothole_bboxes_xywh", [])]
        images.append(([(d.box, d.confidence) for d in found], truths))

    kept = [([p for p in preds if p[1] >= args.conf], truths) for preds, truths in images]
    tp = sum(sum(match(p, t, 0.5)) for p, t in kept)
    fp, fn = sum(len(p) for p, _ in kept) - tp, sum(len(t) for _, t in kept) - tp
    ap = {t: average_precision(images, t) for t in THRESHOLDS}
    seen = [(bool(p), bool(t)) for p, t in kept]
    result = {
        "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "model": detector.version, "provider": detector.provider, "dataset": manifest.get("dataset", str(args.data)),
        "images": len(images), "potholes_labelled": tp + fn, "confidence_threshold": args.conf,
        "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn), "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "map50": round(ap[0.5], 4), "map50_95": round(statistics.mean(ap.values()), 4),
        "boxes": {"true_positive": tp, "false_positive": fp, "false_negative": fn},
        "images_confusion": {"pothole_found": seen.count((True, True)), "pothole_missed": seen.count((False, True)),
                             "clean_flagged": seen.count((True, False)), "clean_ignored": seen.count((False, False))},
        "inference_ms": {"mean": round(statistics.mean(times), 1), "median": round(statistics.median(times), 1)},
        "fps": round(1000 / statistics.mean(times), 2),
    }
    c = result["images_confusion"]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [f"# {result['model']} on {result['dataset']}", "",
             f"{result['images']} images, {result['potholes_labelled']} labelled potholes, confidence {args.conf}, "
             f"{result['provider']}, {result['measured_at']}.", "", "| Measure | Value |", "|---|---:|",
             *(f"| {k} | {result[k]} |" for k in ("precision", "recall", "f1", "map50", "map50_95", "fps")),
             f"| median inference | {result['inference_ms']['median']} ms |", "",
             "Confusion matrix, by image:", "", "| | Flagged | Not flagged |", "|---|---:|---:|",
             f"| Has a pothole | {c['pothole_found']} | {c['pothole_missed']} |",
             f"| Clean road | {c['clean_flagged']} | {c['clean_ignored']} |", ""]
    args.out.with_suffix(".md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
