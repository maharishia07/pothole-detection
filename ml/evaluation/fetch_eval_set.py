"""Download a balanced 50-image held-out India road evaluation set from RDD2022 (test split).

Dataset: dronefreak/RDD2022 (CC BY-SA 4.0)
Creates:
  ml/eval_data/potholes/*.jpg   (25 images with ground-truth 'pothole' boxes)
  ml/eval_data/clean/*.jpg      (25 images with zero damage boxes)
  ml/eval_data/manifest.json    (ground-truth boxes, source URLs, licence metadata)

Usage:
    python ml/fetch_eval_set.py --potholes 25 --clean 25 --country India
"""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

DATASET_ID = "dronefreak/RDD2022"
SPLIT = "test"
LICENCE = "CC BY-SA 4.0"
HF_ROWS_API = "https://datasets-server.huggingface.co/rows"


def fetch_page(offset: int, length: int = 100) -> dict:
    params = urllib.parse.urlencode(
        {
            "dataset": DATASET_ID,
            "config": "default",
            "split": SPLIT,
            "offset": offset,
            "length": length,
        }
    )
    url = f"{HF_ROWS_API}?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "saalaikann-b0-eval/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 0:
        return
    req = urllib.request.Request(url, headers={"User-Agent": "saalaikann-b0-eval/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        dest.write_bytes(resp.read())


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch held-out RDD2022 eval images.")
    parser.add_argument("--out-dir", type=Path, default=Path("ml/eval_data"))
    parser.add_argument("--country", type=str, default="India")
    parser.add_argument("--potholes", type=int, default=25)
    parser.add_argument("--clean", type=int, default=25)
    parser.add_argument("--start-offset", type=int, default=4000)
    parser.add_argument("--end-offset", type=int, default=5758)
    args = parser.parse_args()

    pothole_dir = args.out_dir / "potholes"
    clean_dir = args.out_dir / "clean"
    pothole_dir.mkdir(parents=True, exist_ok=True)
    clean_dir.mkdir(parents=True, exist_ok=True)

    pothole_rows: list[dict] = []
    clean_rows: list[dict] = []
    scanned = 0
    seen_countries: dict[str, int] = {}

    for offset in range(args.start_offset, args.end_offset, 100):
        if len(pothole_rows) >= args.potholes and len(clean_rows) >= args.clean:
            break
        page = fetch_page(offset, length=min(100, args.end_offset - offset))
        for item in page.get("rows", []):
            scanned += 1
            row = item["row"]
            country = row.get("country", "unknown")
            seen_countries[country] = seen_countries.get(country, 0) + 1
            if args.country and country != args.country:
                continue

            cats = row["objects"]["category"]
            bboxes = row["objects"]["bbox"]
            pothole_boxes = [b for b, c in zip(bboxes, cats) if c == "pothole"]

            if pothole_boxes and len(pothole_rows) < args.potholes:
                src = row["image"]["src"]
                filename = Path(urllib.parse.urlparse(src).path).name
                dest = pothole_dir / filename
                download_file(src, dest)
                pothole_rows.append(
                    {
                        "file": f"potholes/{filename}",
                        "label": "pothole",
                        "country": country,
                        "width": row["image"]["width"],
                        "height": row["image"]["height"],
                        "pothole_bboxes_xywh": pothole_boxes,
                        "all_categories": cats,
                        "source_url": src,
                        "row_idx": item["row_idx"],
                    }
                )
            elif len(cats) == 0 and len(clean_rows) < args.clean:
                src = row["image"]["src"]
                filename = Path(urllib.parse.urlparse(src).path).name
                dest = clean_dir / filename
                download_file(src, dest)
                clean_rows.append(
                    {
                        "file": f"clean/{filename}",
                        "label": "clean",
                        "country": country,
                        "width": row["image"]["width"],
                        "height": row["image"]["height"],
                        "pothole_bboxes_xywh": [],
                        "all_categories": [],
                        "source_url": src,
                        "row_idx": item["row_idx"],
                    }
                )

        print(
            f"offset={offset}: scanned={scanned}, "
            f"potholes={len(pothole_rows)}/{args.potholes}, "
            f"clean={len(clean_rows)}/{args.clean}"
        )

    manifest = {
        "dataset": DATASET_ID,
        "split": SPLIT,
        "licence": LICENCE,
        "country_filter": args.country,
        "scanned_rows": scanned,
        "seen_countries": seen_countries,
        "counts": {"potholes": len(pothole_rows), "clean": len(clean_rows)},
        "images": pothole_rows + clean_rows,
    }
    manifest_path = args.out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved manifest with {len(manifest['images'])} images to {manifest_path}")

    if len(pothole_rows) < args.potholes or len(clean_rows) < args.clean:
        raise SystemExit(
            f"Warning: collected {len(pothole_rows)}/{args.potholes} pothole and "
            f"{len(clean_rows)}/{args.clean} clean images. Try adjusting --start-offset."
        )


if __name__ == "__main__":
    main()
