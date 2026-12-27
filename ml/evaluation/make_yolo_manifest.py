#!/usr/bin/env python3
"""Write a manifest.json that ml/evaluate.py can read, for one split of a YOLO-format dataset.

A YOLO split is <split>/images/*.jpg with <split>/labels/<same name>.txt, one box per line:
"class cx cy w h" (0..1). An image whose label file is empty or missing is a clean-road image.
Image paths are written absolute, so the manifest can live outside a read-only dataset folder.

Usage:
    python ml/make_yolo_manifest.py --split /kaggle/input/.../BharatPotHole/test --out /kaggle/working/bharat_test \
        --pothole-class 0 --dataset BharatPotHole --licence "CC BY-SA 4.0"
    python ml/evaluate.py --model <model.onnx> --data /kaggle/working/bharat_test
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", type=Path, required=True, help="folder holding images/ and labels/")
    ap.add_argument("--out", type=Path, required=True, help="folder to write manifest.json into")
    ap.add_argument("--pothole-class", type=int, default=0)
    ap.add_argument("--dataset", default="YOLO dataset")
    ap.add_argument("--licence", default="verify manually")
    args = ap.parse_args()

    images = sorted(p for p in (args.split / "images").iterdir() if p.suffix.lower() in IMAGE_EXTS)
    if not images:
        raise SystemExit(f"No images in {args.split / 'images'}")
    entries = []
    for img in images:
        with Image.open(img) as im:
            w, h = im.size
        label_file = args.split / "labels" / (img.stem + ".txt")
        boxes = []
        if label_file.exists():
            for line in label_file.read_text().splitlines():
                parts = line.split()
                if len(parts) >= 5 and int(float(parts[0])) == args.pothole_class:
                    cx, cy, bw, bh = (float(v) for v in parts[1:5])
                    boxes.append([round((cx - bw / 2) * w, 1), round((cy - bh / 2) * h, 1), round(bw * w, 1), round(bh * h, 1)])
        entries.append(
            {
                "file": str(img.resolve()),
                "label": "pothole" if boxes else "clean",
                "width": w,
                "height": h,
                "pothole_bboxes_xywh": boxes,
            }
        )

    args.out.mkdir(parents=True, exist_ok=True)
    pothole = sum(e["label"] == "pothole" for e in entries)
    manifest = {
        "dataset": args.dataset,
        "split": args.split.name,
        "licence": args.licence,
        "counts": {"pothole": pothole, "clean": len(entries) - pothole},
        "images": entries,
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"{len(entries)} images ({pothole} with potholes, {len(entries) - pothole} clean) -> {args.out / 'manifest.json'}")


if __name__ == "__main__":
    main()
