"""Numbers and hotspots, always calculated from the complaints table."""

from typing import Annotated, Literal
from zoneinfo import ZoneInfo, available_timezones

from fastapi import APIRouter, HTTPException, Query
from pydantic import Field

from app.api.complaints import Filters
from app.core import db
from app.core.security import Staff

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


class ZonedFilters(Filters):
    timezone: str = Field("Asia/Kolkata", max_length=60)

    def zone(self) -> str:
        """Days and months follow the city's clock, not UTC."""
        if self.timezone not in available_timezones():
            raise HTTPException(422, "Unknown time zone.")
        return str(ZoneInfo(self.timezone))


class TrendQuery(ZonedFilters):
    interval: Literal["day", "month"] = "day"
    periods: int = Field(30, ge=1, le=120)


class HotspotQuery(ZonedFilters):
    radius_m: int = Field(200, ge=20, le=2000)
    min_complaints: int = Field(3, ge=2, le=50)


REPAIR_HOURS = "extract(epoch from avg(c.resolved_at - c.first_detected_at) filter (where c.status = 'resolved')) / 3600"


@router.get("/overview")
def overview(user: Staff, query: Annotated[ZonedFilters, Query()]) -> dict:
    where, params = query.where(user)
    with db.transaction() as conn:
        return db.row(conn, f"""select count(*) as total,
              count(*) filter (where c.status = 'pending') as pending, count(*) filter (where c.status = 'verified') as verified,
              count(*) filter (where c.status = 'assigned') as assigned, count(*) filter (where c.status = 'in_progress') as in_progress,
              count(*) filter (where c.status = 'resolved') as resolved, count(*) filter (where c.status = 'rejected') as rejected,
              count(*) filter (where c.status = 'reopened') as reopened,
              count(*) filter (where c.severity = 'high' and c.status not in ('resolved', 'rejected')) as high_severity_open,
              count(*) filter (where c.created_at >= date_trunc('day', now(), :tz)) as new_today,
              -- null, not zero, while nothing has been resolved
              round(cast({REPAIR_HOURS} as numeric), 1) as average_resolution_hours,
              round(100.0 * count(*) filter (where c.status = 'resolved')
                / nullif(count(*) filter (where c.status <> 'rejected'), 0), 1) as resolution_rate
            from complaints c where {where}""", **params, tz=query.zone())


@router.get("/severity")
def severity(user: Staff, query: Annotated[ZonedFilters, Query()]) -> dict:
    where, params = query.where(user)
    with db.transaction() as conn:
        return {"items": db.rows(conn, f"""select c.severity, count(*) as total,
              count(*) filter (where c.status not in ('resolved', 'rejected')) as open
            from complaints c where {where} group by 1 order by array_position(array['high','medium','low'], c.severity)""", **params)}


@router.get("/areas")
def areas(user: Staff, query: Annotated[ZonedFilters, Query()]) -> dict:
    where, params = query.where(user)
    columns = f"""count(*) as total, count(*) filter (where c.status not in ('resolved', 'rejected')) as open,
        count(*) filter (where c.severity = 'high') as high, sum(c.detection_count) as sightings,
        sum(c.reopen_count) as reopened, round(cast({REPAIR_HOURS} as numeric), 1) as average_resolution_hours"""
    with db.transaction() as conn:
        # Places without a known address are shown as null, not hidden and not guessed.
        by_area = db.rows(conn, f"select c.area, c.city, {columns} from complaints c where {where} group by 1, 2 order by total desc limit 30", **params)
        by_road = db.rows(conn, f"""select c.road_name, c.area, {columns} from complaints c
            where {where} and c.road_name is not null group by 1, 2 order by total desc limit 20""", **params)
        by_department = db.rows(conn, f"""select d.id, d.department_name, {columns}, count(*) filter (where c.status = 'resolved') as resolved
            from complaints c join departments d on d.id = c.assigned_department_id where {where} group by 1, 2 order by total desc""", **params)
    return {"areas": by_area, "roads": by_road, "departments": by_department}


@router.get("/trends")
def trends(user: Staff, query: Annotated[TrendQuery, Query()]) -> dict:
    where, params = query.where(user)
    with db.transaction() as conn:
        # generate_series keeps empty days, so a quiet week does not look like a short one.
        items = db.rows(conn, f"""
            with periods as (select generate_series(date_trunc(:unit, now() at time zone :tz) - (:n - 1) * cast('1 ' || :unit as interval),
                date_trunc(:unit, now() at time zone :tz), cast('1 ' || :unit as interval)) as start),
            made as (select date_trunc(:unit, c.created_at at time zone :tz) as start, count(*) as n from complaints c where {where} group by 1),
            fixed as (select date_trunc(:unit, c.resolved_at at time zone :tz) as start, count(*) as n
                from complaints c where {where} and c.resolved_at is not null group by 1)
            select cast(p.start as date) as start, coalesce(m.n, 0) as reported, coalesce(f.n, 0) as resolved
            from periods p left join made m using (start) left join fixed f using (start) order by 1""",
                        **params, unit=query.interval, tz=query.zone(), n=query.periods)
    return {"interval": query.interval, "items": items}


@router.get("/hotspots")
def hotspots(user: Staff, query: Annotated[HotspotQuery, Query()]) -> dict:
    """Groups of complaints that lie close together, worst first, plus weighted points for the heatmap."""
    where, params = query.where(user)
    with db.transaction() as conn:
        clusters = db.rows(conn, f"""
            with chosen as (select c.*, st_transform(c.geog::geometry, 3857) as flat, cos(radians(c.latitude)) as shrink
                from complaints c where {where} and c.status <> 'rejected'),
            -- Web Mercator stretches distances by 1/cos(latitude), so the radius is stretched to match.
            grouped as (select *, st_clusterdbscan(flat, :radius / (select greatest(min(shrink), 0.01) from chosen), :least) over () as cluster from chosen)
            select cluster, count(*) as complaints, sum(detection_count) as sightings,
              count(*) filter (where severity = 'high') as high, count(*) filter (where status <> 'resolved') as open,
              sum(reopen_count) as reopened, avg(latitude) as latitude, avg(longitude) as longitude,
              mode() within group (order by road_name) as road_name, mode() within group (order by area) as area,
              max(last_detected_at) as last_seen
            from grouped where cluster is not null group by cluster
            order by count(*) + 2 * count(*) filter (where severity = 'high') + 2 * sum(reopen_count) desc limit 50""",
                           **params, radius=query.radius_m, least=query.min_complaints)
        points = db.rows(conn, f"""select c.latitude, c.longitude,
              case c.severity when 'high' then 1.0 when 'medium' then 0.6 else 0.3 end as weight
            from complaints c where {where} and c.status <> 'rejected' order by c.created_at desc limit 5000""", **params)
    return {"clusters": clusters, "points": points}
