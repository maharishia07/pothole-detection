"""Decide whether a confirmed pothole is one we already know.

The database finds complaints within the search radius (PostGIS). This picks among them:

* seen in the same frame as this pothole's track -> never the same pothole;
* closer than GPS error can tell apart           -> the same pothole;
* further, but inside the search radius          -> the same only if the pictures also match;
* otherwise                                      -> a different pothole, so a new complaint.
"""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Candidate:
    complaint_id: str
    distance_m: float
    gps_accuracy: float
    status: str
    resolved_at: datetime | None
    image_hash: str | None


@dataclass(frozen=True)
class Match:
    complaint_id: str
    reason: str
    reopen: bool


def hash_similarity(a: str | None, b: str | None) -> float:
    """Share of equal bits in two 64-bit hex hashes; 0 when either is missing."""
    if not a or not b:
        return 0.0
    return 1 - (int(a, 16) ^ int(b, 16)).bit_count() / 64


def choose_match(
    candidates: list[Candidate],
    *,
    gps_accuracy: float,
    detected_at: datetime,
    image_hash: str | None,
    exclude: set[str],
    sure_radius_m: float,
    search_radius_m: float,
    min_similarity: float,
) -> Match | None:
    for c in sorted(candidates, key=lambda c: c.distance_m):
        if c.complaint_id in exclude or c.distance_m > search_radius_m:
            continue
        # Two fixes this far apart can still be one place.
        gps_radius = min(search_radius_m, max(sure_radius_m, (gps_accuracy**2 + c.gps_accuracy**2) ** 0.5))
        if c.distance_m <= gps_radius:
            reason = f"{c.distance_m:.0f} m away, within GPS error ({gps_radius:.0f} m)"
        elif (similarity := hash_similarity(image_hash, c.image_hash)) >= min_similarity:
            reason = f"{c.distance_m:.0f} m away and pictures {similarity:.0%} alike"
        else:
            continue
        # A frame captured before the repair but uploaded after it must not reopen the complaint.
        reopen = c.status == "resolved" and c.resolved_at is not None and detected_at > c.resolved_at
        return Match(c.complaint_id, reason, reopen)
    return None
