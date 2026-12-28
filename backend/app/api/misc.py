"""Locations, notifications, departments, people, local files and health."""

import secrets
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from app.core import db
from app.core.config import get_settings
from app.core.security import CurrentUser, Staff, SuperAdmin
from app.gps.geocode import reverse_geocode
from app.maintenance import upkeep
from app.services.events import audit
from app.services.storage import LocalStorage, get_storage

router = APIRouter()
Latitude = Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)]
Longitude = Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)]


@router.get("/api/locations/reverse-geocode", tags=["locations"])
def geocode(latitude: Latitude, longitude: Longitude, user: Staff) -> dict:
    status, parts = reverse_geocode(latitude, longitude)
    return {"status": status, **parts}


@router.get("/api/locations/nearby-complaints", tags=["locations"])
def nearby(latitude: Latitude, longitude: Longitude, user: Staff, radius_m: Annotated[int, Query(ge=1, le=5000)] = 100) -> dict:
    scope, params = user.complaint_scope()
    with db.transaction() as conn:
        return {"items": db.rows(conn, f"""select c.id, c.complaint_number, c.status, c.severity, c.latitude, c.longitude,
              round(cast(st_distance(c.geog, p.point) as numeric), 1) as distance_m
            from complaints c, (select st_setsrid(st_makepoint(:lng, :lat), 4326)::geography as point) p
            where {scope} and st_dwithin(c.geog, p.point, :radius) order by st_distance(c.geog, p.point) limit 100""",
                                 lat=latitude, lng=longitude, radius=radius_m, **params)}


@router.get("/api/notifications", tags=["notifications"])
def list_notifications(user: CurrentUser, unread_only: bool = False, limit: Annotated[int, Query(ge=1, le=100)] = 30,
                       offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with db.transaction() as conn:
        items = db.rows(conn, """select id, complaint_id, notification_type, message, is_read, created_at from notifications
            where user_id = :user and (not :unread or not is_read) order by created_at desc, id limit :limit offset :offset""",
                        user=user.id, unread=unread_only, limit=limit, offset=offset)
        unread = db.scalar(conn, "select count(*) from notifications where user_id = :user and not is_read", user=user.id)
    return {"items": items, "unread": unread}


@router.patch("/api/notifications/{notification_id}/read", status_code=204, tags=["notifications"])
def mark_read(notification_id: UUID, user: CurrentUser) -> None:
    with db.transaction() as conn:
        if not db.run(conn, "update notifications set is_read = true where id = :id and user_id = :user",
                      id=notification_id, user=user.id):
            raise HTTPException(404, "Notification not found.")


@router.post("/api/notifications/read-all", status_code=204, tags=["notifications"])
def mark_all_read(user: CurrentUser) -> None:
    with db.transaction() as conn:
        db.run(conn, "update notifications set is_read = true where user_id = :user and not is_read", user=user.id)


class Department(BaseModel):
    department_name: str = Field(min_length=1, max_length=120)
    area: str | None = Field(None, max_length=120)
    contact_information: str | None = Field(None, max_length=300)


@router.get("/api/departments", tags=["administration"])
def list_departments(user: Staff) -> dict:
    with db.transaction() as conn:
        return {"items": db.rows(conn, "select id, department_name, area, contact_information from departments order by department_name")}


@router.post("/api/departments", status_code=201, tags=["administration"])
def create_department(body: Department, user: SuperAdmin) -> dict:
    with db.transaction() as conn:
        found = db.row(conn, """insert into departments (department_name, area, contact_information)
            values (:department_name, :area, :contact_information) on conflict (department_name) do nothing
            returning id, department_name, area, contact_information""", **body.model_dump())
        if found is None:
            raise HTTPException(409, "A department with this name exists.")
        audit(conn, user.id, "department.create", "department", found["id"])
    return found


@router.get("/api/users", tags=["administration"])
def list_users(user: SuperAdmin, limit: Annotated[int, Query(ge=1, le=100)] = 50, offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with db.transaction() as conn:
        return {"items": db.rows(conn, """select id, name, email, role, department_id, is_active, created_at
            from users order by created_at desc, id limit :limit offset :offset""", limit=limit, offset=offset),
                "total": db.scalar(conn, "select count(*) from users")}


class UserChange(BaseModel):
    role: Literal["super_admin", "municipal_authority", "department_officer", "monitoring_user"]
    department_id: UUID | None = None
    is_active: bool = True


@router.patch("/api/users/{user_id}", tags=["administration"])
def change_user(user_id: UUID, body: UserChange, user: SuperAdmin) -> dict:
    if user_id == user.id:
        raise HTTPException(409, "You cannot change your own access.")  # so the last admin cannot lock everyone out
    if (body.role == "department_officer") != (body.department_id is not None):
        raise HTTPException(422, "A department officer needs a department; other roles have none.")
    with db.transaction() as conn:
        if body.department_id and not db.scalar(conn, "select true from departments where id = :id", id=body.department_id):
            raise HTTPException(422, "That department does not exist.")
        found = db.row(conn, """update users set role = :role, department_id = :department_id, is_active = :is_active
            where id = :id returning id, name, email, role, department_id, is_active""", id=user_id, **body.model_dump())
        if found is None:
            raise HTTPException(404, "User not found.")
        audit(conn, user.id, "user.access", "user", user_id, **body.model_dump())
    return found


@router.get("/api/files", include_in_schema=False)
def local_file(path: str, expires: int, signature: str) -> Response:
    storage = get_storage()
    if not isinstance(storage, LocalStorage) or not storage.check(path, expires, signature):
        raise HTTPException(403, "This link is not valid or has expired.")
    return Response(storage.load(path), media_type="image/jpeg")


@router.get("/api/upkeep", include_in_schema=False)
def run_upkeep(request: Request) -> dict:
    """Called once a day by Vercel, which proves itself with CRON_SECRET."""
    secret = get_settings().cron_secret
    if not secret or not secrets.compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "Not allowed.")
    return upkeep()


@router.get("/health", tags=["health"])
def health() -> dict:
    """The process is alive."""
    return {"status": "ok", "release": get_settings().release}


@router.get("/ready", tags=["health"])
def ready(request: Request, response: Response) -> dict:
    """The process can do its work: database reachable and model loaded."""
    checks = {"model": getattr(request.app.state, "detector", None) is not None}
    try:
        with db.transaction() as conn:
            checks["database"] = db.scalar(conn, "select count(*) from complaint_number_seq") == 1
    except Exception:
        checks["database"] = False
    response.status_code = 200 if all(checks.values()) else 503
    return {"ready": all(checks.values()), "checks": checks, "release": get_settings().release}
