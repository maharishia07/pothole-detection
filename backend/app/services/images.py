"""Open untrusted uploads safely, and make the evidence pictures."""

import io
import warnings
from dataclasses import dataclass

import cv2
import numpy as np
from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.ml.detector import Detection

EVIDENCE_SIDE = 1600


def read_upload(upload: UploadFile) -> bytes:
    limit = get_settings().max_image_bytes
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The image is larger than {limit // 1_048_576} MB.")
    if not data:
        raise HTTPException(422, "The image is empty.")
    return data


def open_image(data: bytes) -> np.ndarray:
    """RGB pixels. Only pixels leave here, so location data inside the file is dropped."""
    bad = HTTPException(422, "The file is not a readable JPEG, PNG or WebP image.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
            # The size comes from the header, before any pixels are decoded.
            if image.width * image.height > get_settings().max_image_pixels:
                raise HTTPException(413, "The image has too many pixels.")
            if min(image.size) < 64:
                raise HTTPException(422, "The image is too small.")
            image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError,
            Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
        raise bad from error
    image.thumbnail((EVIDENCE_SIDE, EVIDENCE_SIDE))
    return np.asarray(image)


def to_jpeg(image: np.ndarray, quality: int = 82) -> bytes:
    ok, buffer = cv2.imencode(".jpg", cv2.cvtColor(image, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        raise RuntimeError("could not encode the image")
    return buffer.tobytes()


def annotate(image: np.ndarray, detections: list[Detection]) -> np.ndarray:
    result = image.copy()
    height, width = result.shape[:2]
    line = max(2, round(max(height, width) / 400))
    for d in detections:
        x1, y1, x2, y2 = (round(v * s) for v, s in zip(d.box, (width, height, width, height), strict=True))
        cv2.rectangle(result, (x1, y1), (x2, y2), (220, 38, 38), line)
        text, scale = f"{d.label} {d.confidence:.0%}", line / 4
        (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, line)
        top = max(0, y1 - th - 10)
        cv2.rectangle(result, (x1, top), (x1 + tw + 8, top + th + 10), (220, 38, 38), -1)
        cv2.putText(result, text, (x1 + 4, top + th + 4), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), line)
    return result


def crop(image: np.ndarray, box: tuple[float, float, float, float], margin: float = 0.25) -> np.ndarray:
    height, width = image.shape[:2]
    mx, my = (box[2] - box[0]) * margin, (box[3] - box[1]) * margin
    x1, x2 = int(max(0, box[0] - mx) * width), int(np.ceil(min(1, box[2] + mx) * width))
    y1, y2 = int(max(0, box[1] - my) * height), int(np.ceil(min(1, box[3] + my) * height))
    return image[y1:max(y2, y1 + 1), x1:max(x2, x1 + 1)]


def difference_hash(image: np.ndarray) -> str:
    """64-bit hash: similar pictures differ in few bits."""
    small = cv2.resize(cv2.cvtColor(image, cv2.COLOR_RGB2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return f"{int(''.join('1' if b else '0' for b in bits), 2):016x}"


@dataclass(frozen=True)
class Quality:
    sharpness: float
    brightness: float
    problems: list[str]


def check_quality(image: np.ndarray) -> Quality:
    gray = cv2.cvtColor(image, cv2.COLOR_RGB2GRAY)
    gray = cv2.resize(gray, (640, max(1, round(640 * gray.shape[0] / gray.shape[1]))), interpolation=cv2.INTER_AREA)
    sharpness, brightness = float(cv2.Laplacian(gray, cv2.CV_64F).var()), float(gray.mean())
    problems = []
    if sharpness < 40:
        problems.append("The picture is blurred.")
    if brightness < 45:
        problems.append("The picture is too dark.")
    if brightness > 225:
        problems.append("The picture is too bright.")
    return Quality(round(sharpness, 1), round(brightness, 1), problems)
