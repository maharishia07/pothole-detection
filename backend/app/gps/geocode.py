"""Coordinates to an address, through an OpenStreetMap Nominatim server.

A failed lookup leaves the address empty; it is never guessed. Answers are cached, and calls are
spaced out across all API processes to respect the public server's one-per-second rule.
"""

import time
from uuid import UUID

import httpx

from app.core import db
from app.core.config import get_settings
from app.core.observability import log

EMPTY = {"address": None, "road_name": None, "landmark": None, "area": None, "city": None}
LOCK = 727401  # advisory lock that spaces out calls


def parse_answer(data: dict) -> dict:
    parts = data.get("address") or {}

    def first(*keys: str) -> str | None:
        return next((parts[k] for k in keys if parts.get(k)), None)

    return {
        "address": data.get("display_name"),
        "road_name": first("road", "pedestrian", "footway"),
        "landmark": first("amenity", "building", "shop", "tourism", "leisure", "historic", "railway"),
        "area": first("suburb", "neighbourhood", "quarter", "city_district", "village"),
        "city": first("city", "town", "municipality", "county"),
    }


def reverse_geocode(latitude: float, longitude: float) -> tuple[str, dict]:
    """(status, address parts); the status is done, failed or disabled."""
    settings = get_settings()
    if not settings.geocoder_enabled:
        return "disabled", EMPTY
    cell = f"{latitude:.4f},{longitude:.4f}"
    with db.transaction() as conn:
        # Held until the call is finished, so the next caller waits its turn.
        db.run(conn, "select pg_advisory_xact_lock(:key)", key=LOCK)
        cached = db.row(conn, "select result from geocode_cache where cell = :cell", cell=cell)
        if cached:
            return "done", cached["result"]
        started = time.monotonic()
        try:
            answer = httpx.get(settings.geocoder_url, timeout=6, headers={"User-Agent": settings.geocoder_user_agent},
                               params={"lat": f"{latitude:.6f}", "lon": f"{longitude:.6f}", "format": "jsonv2",
                                       "zoom": 18, "accept-language": "en"})
            answer.raise_for_status()
            data = answer.json()
            if "error" in data:
                return "failed", EMPTY
            result = parse_answer(data)
        except (httpx.HTTPError, ValueError) as error:
            log.warning("geocoding failed", extra={"fields": {"kind": type(error).__name__}})
            return "failed", EMPTY
        finally:
            time.sleep(max(0.0, settings.geocoder_min_interval_s - (time.monotonic() - started)))
        db.run(conn, "insert into geocode_cache (cell, result) values (:cell, cast(:result as jsonb)) on conflict do nothing",
               cell=cell, result=db.to_json(result))
    return "done", result


def fill_address(complaint_id: UUID | str) -> None:
    """Runs after the answer was sent: the complaint already exists without its address."""
    with db.transaction() as conn:
        found = db.row(conn, "select latitude, longitude from complaints where id = :id", id=complaint_id)
    if not found:
        return
    status, parts = reverse_geocode(**found)
    with db.transaction() as conn:
        # The position may have improved meanwhile; then a newer lookup owns the address.
        db.run(conn, """update complaints set geocode_status = :status, address = :address, road_name = :road_name,
                 landmark = :landmark, area = :area, city = :city
               where id = :id and latitude = :latitude and longitude = :longitude""",
               id=complaint_id, status=status, **found, **{k: parts.get(k) for k in EMPTY})
