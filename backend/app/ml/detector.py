"""Pothole detector behind one small interface, so the model can be swapped by configuration.

Reads ONNX exports of RF-DETR (outputs `dets` and `labels`) and of YOLOv8/YOLO11 (raw or with
built-in NMS). A `<name>.meta.json` beside the model names the pothole class.
Decoding follows ml/evaluation/evaluate.py (from the SaalaiKann project).
"""

import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from app.ml.tracking import Box

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass(frozen=True)
class Detection:
    box: Box  # fractions of the frame
    confidence: float
    label: str = "pothole"


class Detector(Protocol):
    version: str

    def detect(self, image: np.ndarray, threshold: float | None = None) -> list[Detection]:
        """`image` is height x width x 3, RGB, uint8."""


class OnnxDetector:
    def __init__(self, path: Path, threshold: float, nms_iou: float, threads: int = 0):
        import onnxruntime as ort  # here, so the rest of the app loads without the runtime

        if not path.exists():
            raise FileNotFoundError(f"Model file not found: {path}. Set MODEL_PATH.")
        options = ort.SessionOptions()
        if threads:
            options.intra_op_num_threads = threads
        wanted = ["CUDAExecutionProvider", "CPUExecutionProvider"]
        providers = [p for p in wanted if p in ort.get_available_providers()]
        self.session = ort.InferenceSession(str(path), options, providers=providers)
        self.provider = self.session.get_providers()[0]
        self.version = path.name.removesuffix(".onnx")
        self.threshold, self.nms_iou = threshold, nms_iou

        meta_path = path.parent / f"{path.name.split('.')[0]}.meta.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
        self.class_ids = [int(i) for i in meta.get("pothole_class_ids", [])]
        outputs = [o.name for o in self.session.get_outputs()]
        self.is_rfdetr = "dets" in outputs and "labels" in outputs
        if not self.class_ids:
            if self.is_rfdetr:
                raise ValueError(f"{meta_path} must name pothole_class_ids")
            self.class_ids = [0]

        model_input = self.session.get_inputs()[0]
        self.input_name = model_input.name
        side = model_input.shape[2]
        self.size = side if isinstance(side, int) else 640
        # One inference at a time per process: parallel runs only fight over the same cores.
        self.lock = threading.Lock()

    def detect(self, image: np.ndarray, threshold: float | None = None) -> list[Detection]:
        threshold = self.threshold if threshold is None else threshold
        if self.is_rfdetr:
            tensor = cv2.resize(image, (self.size, self.size), interpolation=cv2.INTER_LINEAR)
            tensor = (tensor.astype(np.float32) / 255 - MEAN) / STD
            dets, labels = self._run(tensor, ["dets", "labels"])
            found = decode_rfdetr(dets[0], labels[0], self.class_ids, threshold)
        else:
            tensor, scale, pad_x, pad_y = letterbox(image, self.size)
            output = self._run(tensor, None)[0][0]
            boxes, scores = decode_yolo(output, self.class_ids, threshold, self.nms_iou)
            height, width = image.shape[:2]
            boxes = (boxes - [pad_x, pad_y, pad_x, pad_y]) / scale / [width, height, width, height]
            found = to_detections(boxes, scores)
        return sorted(found, key=lambda d: -d.confidence)

    def _run(self, tensor: np.ndarray, outputs: list[str] | None) -> list[np.ndarray]:
        batch = np.ascontiguousarray(tensor.transpose(2, 0, 1)[None], dtype=np.float32)
        with self.lock:
            return self.session.run(outputs, {self.input_name: batch})


def letterbox(image: np.ndarray, size: int) -> tuple[np.ndarray, float, int, int]:
    height, width = image.shape[:2]
    scale = min(size / width, size / height)
    new_w, new_h = round(width * scale), round(height * scale)
    pad_x, pad_y = (size - new_w) // 2, (size - new_h) // 2
    canvas = np.full((size, size, 3), 114, dtype=np.uint8)
    canvas[pad_y:pad_y + new_h, pad_x:pad_x + new_w] = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
    return canvas.astype(np.float32) / 255, scale, pad_x, pad_y


def to_detections(boxes: np.ndarray, scores: np.ndarray) -> list[Detection]:
    boxes = np.clip(boxes, 0, 1)
    return [Detection(tuple(round(float(v), 5) for v in box), round(float(score), 4))
            for box, score in zip(boxes, scores, strict=True) if box[2] > box[0] and box[3] > box[1]]


def decode_rfdetr(dets: np.ndarray, labels: np.ndarray, class_ids: list[int], threshold: float) -> list[Detection]:
    """One box per object by design, so no NMS."""
    scores = (1 / (1 + np.exp(-labels[:, class_ids]))).max(axis=1)
    keep = scores >= threshold
    cx, cy, w, h = dets[keep].T
    return to_detections(np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1), scores[keep])


def decode_yolo(output: np.ndarray, class_ids: list[int], threshold: float, nms_iou: float) -> tuple[np.ndarray, np.ndarray]:
    """Boxes come back in the model's input pixels."""
    if output.shape[1] == 6 and output.shape[0] != 5:  # built-in NMS: x1 y1 x2 y2 score class
        keep = (output[:, 4] >= threshold) & np.isin(output[:, 5].round().astype(int), class_ids)
        return output[keep, :4], output[keep, 4]
    if output.shape[0] < output.shape[1]:  # raw export is 4+classes by candidates
        output = output.T
    scores = output[:, [4 + i for i in class_ids]].max(axis=1)
    keep = scores >= threshold
    cx, cy, w, h = output[keep, :4].T
    boxes, scores = np.stack([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], axis=1), scores[keep]
    kept = non_max_suppression(boxes, scores, nms_iou)
    return boxes[kept], scores[kept]


def non_max_suppression(boxes: np.ndarray, scores: np.ndarray, max_iou: float) -> list[int]:
    order, kept = np.argsort(-scores), []
    areas = (boxes[:, 2] - boxes[:, 0]) * (boxes[:, 3] - boxes[:, 1])
    while order.size:
        i, rest = order[0], order[1:]
        kept.append(int(i))
        w = np.minimum(boxes[i, 2], boxes[rest, 2]) - np.maximum(boxes[i, 0], boxes[rest, 0])
        h = np.minimum(boxes[i, 3], boxes[rest, 3]) - np.maximum(boxes[i, 1], boxes[rest, 1])
        shared = np.clip(w, 0, None) * np.clip(h, 0, None)
        order = rest[shared / (areas[i] + areas[rest] - shared) <= max_iou]
    return kept
