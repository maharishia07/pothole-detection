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
    found = [(p, d) for p in photos("potholes")[:8] if (d := model.detect(p, 0.1))]
    assert found, "nothing found in eight pothole photos"
    for image, everything in found:
        assert all(0 <= v <= 1 for d in everything for v in d.box)
        assert [d.confidence for d in everything] == sorted((d.confidence for d in everything), reverse=True)
        middle = everything[len(everything) // 2].confidence
        assert model.detect(image, middle + 0.0001) == [d for d in everything if d.confidence > middle + 0.0001]
