"""Daily upkeep, called by Vercel through /api/upkeep. By hand: python -m app.maintenance

Looks up addresses that failed or were cut off. Deletes detections never confirmed as a pothole
(with their photos), old retry answers and counters.
Evidence that belongs to a complaint is never touched.
"""

import time

from app.core import db
from app.core.config import get_settings
from app.core.observability import log, set_up_logging
from app.gps.geocode import fill_address
from app.services.storage import get_storage

KEEP_UNCONFIRMED_DAYS = 7


def retry_addresses(limit: int = 100, seconds: float = 200) -> int:
    with db.transaction() as conn:
        # After a week the map data simply has no address there. Random order, so a few bad places cannot block the rest.
        ids = [r["id"] for r in db.rows(conn, """select id from complaints where geocode_status in ('pending', 'failed')
            and created_at between now() - interval '7 days' and now() - interval '5 minutes' order by random() limit :limit""",
                                        limit=limit)]
    # Vercel stops a call after 300 seconds. What is left waits for the next day.
    end, done = time.monotonic() + seconds, 0
    for complaint_id in ids:
        if time.monotonic() > end:
            break
        fill_address(complaint_id)
        done += 1
    return done


def upkeep() -> dict:
    result = {**clean_up(), "addresses": retry_addresses()}
    log.info("upkeep finished", extra={"fields": result})
    return result


def clean_up() -> dict:
    with db.transaction() as conn:
        # A frame can hold two potholes: its photo goes only when no complaint uses it.
        paths = [r["image_url"] for r in db.rows(conn, """select image_url from detections group by image_url
            having bool_and(complaint_id is null) and max(created_at) < now() - make_interval(days => :days) limit 5000""",
                                                 days=KEEP_UNCONFIRMED_DAYS)]
    for start in range(0, len(paths), 100):
        part = paths[start:start + 100]
        get_storage().delete([*part, *(p.removesuffix(".jpg") + "-boxes.jpg" for p in part)])
        with db.transaction() as conn:
            db.run(conn, "delete from detections where image_url = any(:paths) and complaint_id is null", paths=part)
    with db.transaction() as conn:
        # Kept a day longer than the oldest frame accepted, so a late retry still finds its answer.
        frames = db.run(conn, "delete from processed_frames where created_at < now() - make_interval(days => :days)",
                        days=get_settings().max_frame_age_days + 1)
        db.run(conn, "delete from rate_limits where window_start < now() - interval '1 hour'")
    return {"photos": len(paths), "frames": frames}


if __name__ == "__main__":
    set_up_logging()
    upkeep()
