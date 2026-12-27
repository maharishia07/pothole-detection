"""Look at an after-repair picture. Separate from the reporting pipeline.

It never declares a repair good. A missing detection can also mean a different angle, bad light or
a parked car, so the best result is "not visible", and a person always decides.
"""

import cv2
import numpy as np

from app.ml.detector import Detector
from app.services.images import check_quality

# Lower than for reporting: here, missing a pothole is the worse mistake.
SENSITIVE_THRESHOLD = 0.25


def verify_repair(before: np.ndarray, after: np.ndarray, detector: Detector) -> dict:
    quality = check_quality(after)
    found = detector.detect(after, SENSITIVE_THRESHOLD)
    similarity = scene_similarity(before, after)
    details = {
        "problems": list(quality.problems), "sharpness": quality.sharpness, "brightness": quality.brightness,
        "scene_similarity": similarity, "potholes_found": len(found),
        "boxes": [{"box": list(d.box), "confidence": d.confidence} for d in found], "model_version": detector.version,
    }
    if found:
        return {"result": "pothole_visible", "confidence": found[0].confidence, "details": details}
    if similarity < 0.1:
        details["problems"].append("The two pictures may not show the same place.")
    return {"result": "inconclusive" if details["problems"] else "not_visible", "confidence": None, "details": details}


def scene_similarity(before: np.ndarray, after: np.ndarray) -> float:
    """Share of matched landmarks (kerbs, walls, markings) between the pictures, 0 to 1."""
    orb = cv2.ORB_create(800)

    def features(image: np.ndarray):
        scale = 800 / max(image.shape[:2])
        gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
        return orb.detectAndCompute(cv2.resize(gray, None, fx=scale, fy=scale), None)

    (points_a, a), (points_b, b) = features(before), features(after)
    if a is None or b is None or len(a) < 10 or len(b) < 10:
        return 0.0
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(a, b, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 8:
        return round(len(good) / min(len(a), len(b)), 3)
    _, mask = cv2.findHomography(np.float32([points_a[m.queryIdx].pt for m in good]),
                                 np.float32([points_b[m.trainIdx].pt for m in good]), cv2.RANSAC, 6.0)
    return round(float(mask.sum()) / min(len(a), len(b)), 3) if mask is not None else 0.0
