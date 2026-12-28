"""Rebuild the API folder as Vercel will unpack it, check its size, start it there, and time the model on one processor."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

LIMIT_MB = 500  # Vercel's limit for Python, unpacked
out = Path(".vercel/output/services")
packed = out / "api/functions/fastapi.func"
target = Path(tempfile.mkdtemp())
for source in packed.rglob("*"):
    if source.is_file():
        place = target / source.relative_to(packed)
        place.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(source, place)
for name, source in json.loads((packed / ".vc-config.json").read_text())["filePathMap"].items():
    (target / name).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, target / name)
size = sum(f.stat().st_size for f in target.rglob("*") if f.is_file()) / 1e6
print(f"API: {size:.0f} MB of {LIMIT_MB}")
assert size < LIMIT_MB, "too large for Vercel"
assert (out / "web/static/index.html").exists(), "the dashboard is missing"
libraries = next(Path("backend/.vercel/python").rglob("site-packages"))
sizes = {p.name: sum(f.stat().st_size for f in p.rglob("*") if f.is_file()) / 1e6 for p in libraries.iterdir() if p.is_dir()}
print("libraries:", ", ".join(f"{n} {s:.0f}" for n, s in sorted(sizes.items(), key=lambda x: -x[1])[:12]), f"- all {sum(sizes.values()):.0f} MB")
for f in Path(".vercel/output").rglob("*.json"):
    text = f.read_text()
    print(f, "bom1" in text, "/api/upkeep" in text)
print(sorted({n.split("/")[1] for n in json.loads((packed / ".vc-config.json").read_text())["filePathMap"] if n.startswith("_") and "/" in n}))

env = {"PATH": os.environ["PATH"], "PYTHONPATH": f"_vendor:{libraries.resolve()}", "PYTHONNOUSERSITE": "1", "HOME": str(target)}
speed = """
import time, resource, numpy as np
from app.core.config import get_settings
from app.ml.detector import OnnxDetector
s = get_settings(); start = time.time(); d = OnnxDetector(s.model_path, 0.5, 0.45, 1); print(f"model loads in {time.time() - start:.1f} s")
picture = np.random.default_rng(1).integers(0, 255, (1200, 1600, 3), dtype=np.uint8); d.detect(picture); start = time.time()
for _ in range(5): d.detect(picture)
print(f"{(time.time() - start) / 5:.2f} s for a picture, {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024} MB memory")
"""
subprocess.run(["taskset", "-c", "0", sys.executable, "-c", speed], cwd=target, env=env, check=True)

server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", "8100"], cwd=target, env=env)
try:
    for _ in range(60):
        time.sleep(1)
        try:
            urllib.request.urlopen("http://127.0.0.1:8100/ready", timeout=15)
        except urllib.error.HTTPError as error:  # 503: there is no database here
            answer = json.loads(error.read())
            assert answer["checks"] == {"model": True, "database": False}, answer
            print("starts from the packed files, with its model")
            break
        except OSError:
            continue
    else:
        sys.exit("the API did not start")
finally:
    server.terminate()
