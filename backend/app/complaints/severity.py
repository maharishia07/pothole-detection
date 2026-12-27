"""Estimated VISUAL severity, separate from the detector.

One ordinary camera cannot measure depth or true size, so this only grades how large the pothole
looks. Officials can correct it by hand.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class SeverityConfig:
    medium_score: float
    high_score: float
    full_area: float
    full_width: float


@dataclass(frozen=True)
class Severity:
    level: str
    score: float
    reasons: list[str]


def estimate_severity(box: tuple[float, float, float, float], confidence: float, config: SeverityConfig) -> Severity:
    """`box` is x1, y1, x2, y2 as fractions of the frame."""
    x1, y1, x2, y2 = box
    width, height = max(0.0, x2 - x1), max(0.0, y2 - y1)
    area = width * height

    # Something high in the frame is further away and looks smaller than it is, so its size is
    # scaled up: by 1 at the bottom edge, rising to 2 at half height and above.
    distance_factor = 1 + min(1.0, max(0.0, (1 - y2) / 0.5))
    size = min(1.0, area * distance_factor**2 / config.full_area)
    coverage = min(1.0, width * distance_factor / config.full_width)

    raw = 0.6 * size + 0.4 * coverage
    # An unsure detection should not raise a high-severity alarm on its own.
    score = round(raw * (0.7 + 0.3 * confidence), 4)
    level = "high" if score >= config.high_score else "medium" if score >= config.medium_score else "low"

    reasons = [
        f"Covers {area:.1%} of the picture and {width:.0%} of its width.",
        f"Model confidence is {confidence:.0%}.",
        f"Score {score:.2f}: medium starts at {config.medium_score:.2f}, high at {config.high_score:.2f}.",
        "Estimated from the picture only. Depth and real size were not measured.",
    ]
    if distance_factor > 1.2:
        reasons.insert(1, "It is further from the camera, so its size was scaled up.")
    return Severity(level, score, reasons)
