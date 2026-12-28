"""Rules that need no database: tracking, duplicates, severity, workflow, decoding, uploads."""

import io
import json
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest
from fastapi import HTTPException
from PIL import Image

from app.complaints.matching import Candidate, choose_match, hash_similarity
from app.complaints.severity import SeverityConfig, estimate_severity
from app.complaints.workflow import TRANSITIONS, transition_error
from app.core.config import Settings
from app.ml.detector import decode_rfdetr, decode_yolo, non_max_suppression
from app.ml.second_look import LABELS, SIDE, close_up_views, cut, judge, square_around
from app.ml.tracking import Track, metres_between, update_tracks
from app.services.images import difference_hash, open_image

LIMITS = dict(max_gap_s=6, max_move_m=40, min_iou=0.1, max_centre_distance=0.35)
LEFT, RIGHT = (0.05, 0.6, 0.2, 0.7), (0.75, 0.6, 0.95, 0.7)
NOW = datetime(2026, 12, 27, 10, 0, tzinfo=UTC)


def step(tracks, boxes, at, lat=13.0, lng=80.0):
    return update_tracks(tracks, [(b, 0.8) for b in boxes], at, lat, lng, **LIMITS)


def test_same_pothole_over_frames_is_one_track():
    tracks, _ = step([], [LEFT], 0)
    tracks, matched = step(tracks, [(0.06, 0.7, 0.22, 0.82)], 1)
    assert len(tracks) == 1 and matched[0].hits == 2


def test_second_look_names_what_it_sees_instead():
    names = ["a pothole", "a deep pothole", "food", "a wall"]
    sure, doubtful = judge(np.array([30.0, 29, 20, 21]), names, 2), judge(np.array([20.0, 20, 30, 21]), names, 2)
    assert sure.pothole_score > 0.99 and sure.looks_like == "a wall"
    assert doubtful.pothole_score < 0.01 and doubtful.looks_like == "food"


def test_second_look_square_stays_inside_the_picture():
    picture = np.zeros((300, 400, 3), np.uint8)
    for box in [(0, 0, 0.01, 0.01), (0.95, 0.9, 1, 1), (0, 0, 1, 1), (0.4, 0, 0.5, 1)]:
        assert square_around(picture, box).shape == (SIDE, SIDE, 3)


def test_close_up_views_are_squares_in_the_middle():
    for height, width in ((1600, 1200), (300, 900)):
        picture = np.zeros((height, width, 3), np.uint8)
        whole, half = close_up_views(picture)
        assert max(whole[2] - whole[0], whole[3] - whole[1]) == pytest.approx(1)  # touches two edges
        assert (half[2] - half[0]) * 2 == pytest.approx(whole[2] - whole[0])
        assert cut(picture, whole).shape == cut(picture, half).shape == (SIDE, SIDE, 3)


def test_second_look_labels_are_complete():
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    vectors = np.array(labels["vectors"])
    assert vectors.shape == (len(labels["names"]), 512) and 0 < labels["potholes"] < len(labels["names"])
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-3)
    assert all(("pothole" in n or "hole" in n) for n in labels["names"][: labels["potholes"]])


def test_two_potholes_in_one_frame_stay_apart():
    tracks, _ = step([], [LEFT, RIGHT], 0)
    tracks, matched = step(tracks, [RIGHT, LEFT], 1)
    assert len(tracks) == 2 and [t.hits for t in matched] == [2, 2]
    assert matched[0].seen_with == [matched[1].id]


@pytest.mark.parametrize("at,lat", [(10, 13.0), (1, 13.001)], ids=["too late", "too far"])
def test_track_is_not_continued(at, lat):
    first, _ = step([], [LEFT], 0)
    _, matched = step(first, [LEFT], at, lat)
    assert matched[0].hits == 1 and matched[0].id != first[0].id


def test_late_frame_confirms_but_does_not_move_the_track_back():
    tracks, _ = step([], [LEFT], 5)
    _, matched = step(tracks, [(0.06, 0.5, 0.2, 0.6)], 3)
    assert (matched[0].hits, matched[0].first_at, matched[0].last_at, matched[0].box) == (2, 3, 5, LEFT)


def test_track_survives_storage():
    tracks, _ = step([], [LEFT], 0)
    assert Track.from_dict(tracks[0].to_dict()) == tracks[0]


def test_distance():
    assert metres_between(13, 80, 13.001, 80) == pytest.approx(111.2, abs=0.5)


def candidate(distance, **kw):
    return Candidate(**{"complaint_id": "a", "distance_m": distance, "gps_accuracy": 5, "status": "pending",
                        "resolved_at": None, "image_hash": "0" * 16, **kw})


def match(*candidates, accuracy=5, image_hash="f" * 16, exclude=(), at=NOW):
    return choose_match(list(candidates), gps_accuracy=accuracy, detected_at=at, image_hash=image_hash, exclude=set(exclude),
                        sure_radius_m=10, search_radius_m=50, min_similarity=0.85)


def test_duplicates_follow_distance_gps_error_and_pictures():
    assert match(candidate(8)).complaint_id == "a"
    assert match(candidate(30)) is None, "30 m away with good GPS and another picture is another pothole"
    assert match(candidate(30), accuracy=30).complaint_id == "a", "poor GPS cannot tell them apart"
    assert match(candidate(30), image_hash="0" * 16).complaint_id == "a", "the pictures match"
    assert match(candidate(60), image_hash="0" * 16) is None, "outside the search radius"
    assert match(candidate(2), exclude=["a"]) is None, "both were in one frame"
    assert match(candidate(9), candidate(3, complaint_id="b")).complaint_id == "b", "the nearest wins"


def test_only_a_detection_after_the_repair_reopens():
    fixed = candidate(5, status="resolved", resolved_at=NOW)
    assert match(fixed, at=NOW + timedelta(minutes=1)).reopen
    assert not match(fixed, at=NOW - timedelta(minutes=1)).reopen
    assert not match(candidate(5, status="rejected"), at=NOW).reopen


def test_hash_similarity():
    assert hash_similarity("0" * 16, "0" * 16) == 1
    assert hash_similarity("0" * 16, "f" * 16) == 0
    assert hash_similarity(None, "0" * 16) == 0


CONFIG = SeverityConfig(0.35, 0.65, 0.12, 0.5)


def test_severity_levels_and_wording():
    assert estimate_severity((0.48, 0.9, 0.52, 0.92), 0.9, CONFIG).level == "low"
    assert estimate_severity((0.3, 0.75, 0.6, 0.95), 0.9, CONFIG).level == "medium"
    big = estimate_severity((0.1, 0.5, 0.9, 0.95), 0.9, CONFIG)
    assert big.level == "high" and 0 <= big.score <= 1
    assert any("Depth and real size were not measured" in r for r in big.reasons)


def test_severity_counts_distance_and_confidence():
    near, far = estimate_severity((0.4, 0.88, 0.5, 0.98), 0.8, CONFIG), estimate_severity((0.4, 0.4, 0.5, 0.5), 0.8, CONFIG)
    assert far.score > near.score
    assert estimate_severity(LEFT, 0.9, CONFIG).score > estimate_severity(LEFT, 0.5, CONFIG).score


def test_workflow():
    assert transition_error("pending", "verified", "municipal_authority", False) is None
    assert transition_error("pending", "verified", "department_officer", True)[0] == 403
    assert transition_error("pending", "resolved", "super_admin", True)[0] == 409
    assert transition_error("verified", "assigned", "super_admin", False)[0] == 409
    for targets in TRANSITIONS.values():
        assert not any("monitoring_user" in roles for roles in targets.values())


def test_decode_rfdetr():
    dets = np.array([[0.5, 0.5, 0.2, 0.2], [0.2, 0.2, 0.1, 0.1]], dtype=np.float32)
    found = decode_rfdetr(dets, np.array([[2.0, -9], [-2.0, 9]], dtype=np.float32), [0], 0.5)
    assert len(found) == 1 and found[0].box == pytest.approx((0.4, 0.4, 0.6, 0.6)) and found[0].confidence == pytest.approx(0.8808, abs=1e-3)


def test_decode_yolo_raw_and_built_in_nms():
    raw = np.zeros((5, 8400), dtype=np.float32)
    raw[:, 0], raw[:, 1], raw[:, 2] = [100, 100, 40, 40, 0.9], [102, 100, 40, 40, 0.8], [400, 400, 40, 40, 0.7]
    boxes, scores = decode_yolo(raw, [0], 0.5, 0.45)
    assert scores.tolist() == pytest.approx([0.9, 0.7]) and boxes[0].tolist() == [80, 80, 120, 120]
    boxes, scores = decode_yolo(np.array([[1, 2, 3, 4, 0.9, 0], [1, 2, 3, 4, 0.9, 1], [1, 2, 3, 4, 0.1, 0]]), [0], 0.5, 0.45)
    assert len(boxes) == 1


def test_nms_of_nothing():
    assert non_max_suppression(np.zeros((0, 4)), np.zeros(0), 0.5) == []


def encoded(size=(200, 100), kind="JPEG", **kw):
    buffer = io.BytesIO()
    Image.new("RGB", size, (90, 90, 90)).save(buffer, kind, **kw)
    return buffer.getvalue()


def test_upload_is_turned_upright_and_accepts_three_formats():
    exif = Image.Exif()
    exif[0x0112] = 6
    assert open_image(encoded(exif=exif)).shape == (200, 100, 3)
    assert open_image(encoded(kind="PNG")).shape == open_image(encoded(kind="WEBP")).shape == (100, 200, 3)


@pytest.mark.parametrize("data", [b"hello", b"", encoded()[:60], b"<svg onload=alert(1)>", encoded(kind="GIF"), encoded((20, 20))])
def test_bad_uploads_are_refused(data):
    with pytest.raises(HTTPException) as error:
        open_image(data)
    assert error.value.status_code == 422


def test_pixel_bomb_is_refused_from_its_header():
    with pytest.raises(HTTPException) as error:
        open_image(encoded((6000, 5000), "PNG"))
    assert error.value.status_code == 413


def test_similar_pictures_have_similar_hashes():
    rng = np.random.default_rng(1)
    scene = np.kron(rng.integers(0, 255, (9, 9), dtype=np.uint8), np.ones((30, 30), dtype=np.uint8))
    a = np.stack([scene] * 3, axis=2)
    b = np.clip(a.astype(int) + 12, 0, 255).astype(np.uint8)
    c = np.stack([scene.T[::-1]] * 3, axis=2)
    assert hash_similarity(difference_hash(a), difference_hash(b)) > 0.9 > hash_similarity(difference_hash(a), difference_hash(c))


def test_production_refuses_unsafe_settings():
    good = dict(_env_file=None, app_env="production", supabase_url="https://x", supabase_publishable_key="p",
                supabase_secret_key="s", cors_origins="https://city.example")
    Settings(**good)
    for bad in ({"supabase_secret_key": ""}, {"cors_origins": "*"}, {"storage_backend": "local"}, {"behind_vercel": True}):
        with pytest.raises(ValueError):
            Settings(**{**good, **bad})
