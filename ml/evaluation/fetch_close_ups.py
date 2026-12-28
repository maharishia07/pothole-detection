"""Web photos of potholes and of ordinary streets, for the close-up check. Never committed: their licences are unknown.

    python ml/evaluation/fetch_close_ups.py ml/evaluation/close_ups
"""

import io
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

SOURCE = {"dataset": "taroii/pothole-detection", "config": "default", "split": "train"}
OFFSETS = range(0, 200, 20)  # ten photos from each


def get(url: str) -> bytes:
    for wait in (2, 5, 15, 30, None):
        try:
            with urllib.request.urlopen(url, timeout=30) as answer:
                return answer.read()
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


out = Path(sys.argv[1])
for name in ("streets", "potholes"):
    (out / name).mkdir(parents=True, exist_ok=True)
for offset in OFFSETS:
    page = json.loads(get("https://datasets-server.huggingface.co/rows?" + urllib.parse.urlencode({**SOURCE, "offset": offset, "length": 10})))
    for item in page["rows"]:
        photo = Image.open(io.BytesIO(get(item["row"]["image"]["src"]))).convert("RGB")
        photo.thumbnail((1200, 1200))
        photo.save(out / ("potholes" if item["row"]["label"] else "streets") / f"{item['row_idx']:03}.jpg", quality=92)
(out / "done").touch()
print({p.name: len(list(p.glob("*.jpg"))) for p in out.iterdir() if p.is_dir()})
