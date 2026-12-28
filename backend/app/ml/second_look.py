"""A second opinion on each detected spot: is it a road pothole, or something else that has a hole?

The detector has only ever seen roads, so a cup or a bag can look like a pothole to it. CLIP knows everyday
things. It compares the spot with a fixed list of descriptions, whose vectors are in second_look_labels.json
(how they were made: docs/ML_DOCUMENTATION.md). It cannot tell a road patch or a shadow from a pothole.
"""

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import numpy as np
from PIL import Image

from app.ml.detector import Detection

LABELS = Path(__file__).with_name("second_look_labels.json")
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)[:, None, None]
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)[:, None, None]
SIDE = 224
AROUND = 2.5  # the square sent to CLIP is this many times the spot, because the surroundings show it is a road
MAX_SPOTS = 4  # per picture, most confident first; keeps the answer quick


@dataclass(frozen=True)
class Look:
    pothole_score: float  # 0..1, the share of CLIP's belief that goes to the pothole descriptions
    looks_like: str  # the best description that is not a pothole


class SecondLook(Protocol):
    def look(self, image: np.ndarray, found: list[Detection]) -> list[Look | None]: ...


def square_around(image: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    height, width = image.shape[:2]
    side = min(max((box[2] - box[0]) * width, (box[3] - box[1]) * height, 48) * AROUND, max(width, height))

    def span(low: float, high: float, full: int) -> tuple[int, int]:
        start = max(0.0, min((low + high) / 2 * full - side / 2, full - side))
        return int(start), int(min(full, start + side))

    (x1, x2), (y1, y2) = span(box[0], box[2], width), span(box[1], box[3], height)
    return np.asarray(Image.fromarray(image[y1:y2, x1:x2]).resize((SIDE, SIDE), Image.Resampling.BICUBIC))


def judge(similarity: np.ndarray, names: list[str], potholes: int) -> Look:
    """similarity: CLIP's score for each description; the first `potholes` of them describe potholes."""
    belief = np.exp(similarity - similarity.max())
    belief /= belief.sum()
    return Look(float(min(1.0, belief[:potholes].sum())), names[potholes + int(belief[potholes:].argmax())])


class ClipSecondLook:
    def __init__(self, path: Path, threads: int = 0):
        import onnxruntime as ort

        options = ort.SessionOptions()
        if threads:
            options.intra_op_num_threads = threads
        self.session = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        labels = json.loads(LABELS.read_text(encoding="utf-8"))
        self.names, self.potholes = labels["names"], labels["potholes"]
        self.vectors = np.array(labels["vectors"], np.float32)
        self.lock = threading.Lock()

    def look(self, image: np.ndarray, found: list[Detection]) -> list[Look | None]:
        """One answer for each detection, in the same order; None for spots beyond MAX_SPOTS."""
        order = sorted(range(len(found)), key=lambda i: -found[i].confidence)[:MAX_SPOTS]
        looks: list[Look | None] = [None] * len(found)
        for i in order:
            pixels = square_around(image, found[i].box).transpose(2, 0, 1).astype(np.float32) / 255
            with self.lock:
                vector = self.session.run(["image_embeds"], {"pixel_values": ((pixels - MEAN) / STD)[None]})[0][0]
            looks[i] = judge(100 * self.vectors @ (vector / np.linalg.norm(vector)), self.names, self.potholes)
        return looks
