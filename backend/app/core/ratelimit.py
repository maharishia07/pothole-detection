"""Per-minute limits kept in Postgres, so they hold across every API process."""

from fastapi import HTTPException

from app.core import db


def check_rate(bucket: str, per_minute: int, cost: int = 1) -> None:
    with db.transaction() as conn:
        hits = db.scalar(conn, """
            insert into rate_limits as r (bucket, window_start, hits)
            values (:bucket, date_trunc('minute', now()), :cost)
            on conflict (bucket, window_start) do update set hits = r.hits + :cost
            returning hits""", bucket=bucket, cost=cost)
    if hits > per_minute:
        raise HTTPException(429, "Too many requests. Wait a minute and try again.", headers={"Retry-After": "60"})
