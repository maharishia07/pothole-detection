"""The model that ships, on real road photos (RDD2022 test split, fetched by CI)."""

import os
from pathlib import Path

import pytest

from app.core.config import Settings
from app.ml.detector import OnnxDetector
from app.services.images import open_image

DATA = Path(os.environ.get("EVAL_DATA", "../ml/evaluation/eval_data"))
pytestmark = pytest.mark.skipif(not DATA.exists(), reason="road photos not downloaded (CI job 'model' fetches them)")


@pytest.fixture(scope="module")
def model():
    s = Settings(_env_file=None)
    return OnnxDetector(s.model_path, s.confidence_threshold, s.nms_iou)


def photos(folder):
    return [open_image(p.read_bytes()) for p in sorted((DATA / folder).glob("*.jpg"))]


def test_finds_potholes_and_mostly_ignores_clean_roads(model):
    potholes, clean = photos("potholes"), photos("clean")
    assert len(potholes) >= 20 and len(clean) >= 20
    hits, false_alarms = (sum(bool(model.detect(p)) for p in group) for group in (potholes, clean))
    # Floors that catch a broken model or decoder. The measured numbers are in ml/evaluation/results.
    assert hits >= 0.5 * len(potholes), f"{hits}/{len(potholes)} found"
    assert false_alarms <= 0.15 * len(clean), f"{false_alarms}/{len(clean)} false alarms"


def test_threshold_filters_and_boxes_are_inside_the_frame(model):
    image = photos("potholes")[0]
    everything = model.detect(image, 0.01)
    assert everything and len(model.detect(image, 0.99)) <= len(everything)
    assert all(0 <= v <= 1 for d in everything for v in d.box)
    assert [d.confidence for d in everything] == sorted((d.confidence for d in everything), reverse=True)
