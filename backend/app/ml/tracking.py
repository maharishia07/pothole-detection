"""Follow potholes across frames, so one pothole becomes one report.

Pure logic: state goes in as plain dicts and comes out as plain dicts, so it can be stored
between requests and tested without a camera or a database.
"""

import math
from dataclasses import asdict, dataclass, field
from uuid import uuid4

Box = tuple[float, float, float, float]  # x1, y1, x2, y2 as fractions of the frame


@dataclass
class Track:
    id: str
    box: Box
    hits: int
    first_at: float  # unix seconds, capture time
    last_at: float
    latitude: float
    longitude: float
    best_confidence: float
    complaint_id: str | None = None
    # Tracks seen in the same frame as this one: they are certainly different potholes.
    seen_with: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Track":
        return cls(**{**data, "box": tuple(data["box"])})


def iou(a: Box, b: Box) -> float:
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    shared = width * height
    return shared / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared)


def centre_distance(a: Box, b: Box) -> float:
    return math.hypot((a[0] + a[2] - b[0] - b[2]) / 2, (a[1] + a[3] - b[1] - b[3]) / 2)


def metres_between(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    h = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return 2 * 6_371_008.8 * math.asin(min(1.0, math.sqrt(h)))


def update_tracks(
    tracks: list[Track],
    detections: list[tuple[Box, float]],
    at: float,
    latitude: float,
    longitude: float,
    *,
    max_gap_s: float,
    max_move_m: float,
    min_iou: float,
    max_centre_distance: float,
) -> tuple[list[Track], list[Track]]:
    """Return (tracks still open, the track of each detection in order)."""
    # abs(): a late upload may carry a frame older than the newest one already processed.
    near = [t for t in tracks
            if abs(at - t.last_at) <= max_gap_s
            and metres_between(latitude, longitude, t.latitude, t.longitude) <= max_move_m]

    pairs = []
    for d, (box, _) in enumerate(detections):
        for t, track in enumerate(near):
            overlap, distance = iou(box, track.box), centre_distance(box, track.box)
            if overlap >= min_iou or distance <= max_centre_distance:
                pairs.append((-overlap, distance, d, t))
    pairs.sort()

    # Best pairs first; each detection and each track is used once per frame.
    matched: dict[int, int] = {}
    for _, _, d, t in pairs:
        if d not in matched and t not in matched.values():
            matched[d] = t

    result: list[Track] = []
    for d, (box, confidence) in enumerate(detections):
        if d in matched:
            track = near[matched[d]]
            track.hits += 1
            if at >= track.last_at:
                track.box, track.last_at = box, at
                track.latitude, track.longitude = latitude, longitude
            track.first_at = min(track.first_at, at)
            track.best_confidence = max(track.best_confidence, confidence)
        else:
            track = Track(str(uuid4()), box, 1, at, at, latitude, longitude, confidence)
        result.append(track)

    ids = [t.id for t in result]
    for track in result:
        track.seen_with = sorted({*track.seen_with, *ids} - {track.id})

    newest = max([at, *(t.last_at for t in tracks)])
    still_open = [t for t in tracks if t.id not in ids and newest - t.last_at <= max_gap_s]
    return still_open + result, result
