"""Complaint management for authority staff."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, Query, UploadFile
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.complaints.workflow import allowed_transitions, transition_error
from app.core import db
from app.core.security import Staff, User
from app.gps.geocode import fill_address
from app.services import images
from app.services.events import add_history, audit, notify
from app.services.storage import get_storage, with_links

router = APIRouter(prefix="/api/complaints", tags=["complaints"])

Status = Literal["pending", "verified", "assigned", "in_progress", "resolved", "rejected", "reopened"]
Level = Literal["low", "medium", "high"]
Coordinate = Annotated[float, Form(allow_inf_nan=False)]

FIELDS = """c.id, c.complaint_number, c.latitude, c.longitude, c.gps_accuracy, c.address, c.road_name, c.landmark, c.area,
  c.city, c.geocode_status, c.severity, c.severity_score, c.severity_reasons, c.severity_source, c.confidence, c.doubt, c.image_url,
  c.annotated_image_url, c.source_type, c.status, c.assigned_department_id, d.department_name, c.detection_count,
  c.reopen_count, c.first_detected_at, c.last_detected_at, c.created_at, c.updated_at, c.resolution_image_url, c.resolved_at"""
SORTS = {
    "newest": "c.created_at desc, c.id",
    "oldest": "c.created_at, c.id",
    "severity": "array_position(array['high','medium','low'], c.severity), c.created_at desc, c.id",
    "last_seen": "c.last_detected_at desc, c.id",
}


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    search: str | None = Field(None, max_length=60)
    status: list[Status] = []
    severity: list[Level] = []
    area: str | None = Field(None, max_length=120)
    department_id: UUID | None = None
    from_date: AwareDatetime | None = None
    to_date: AwareDatetime | None = None

    def where(self, user: User) -> tuple[str, dict]:
        """Values are always bound parameters; only fixed text is joined into the SQL."""
        scope, params = user.complaint_scope()
        parts = [scope]
        if self.search:
            # strpos, not like: % and _ typed by a person are ordinary characters.
            parts.append("strpos(lower(c.complaint_number), lower(:search)) > 0")
        if self.status:
            parts.append("c.status = any(:status)")
        if self.severity:
            parts.append("c.severity = any(:severity)")
        if self.area:
            parts.append("c.area = :area")
        if self.department_id:
            parts.append("c.assigned_department_id = :department_id")
        if self.from_date:
            parts.append("c.created_at >= :from_date")
        if self.to_date:
            parts.append("c.created_at < :to_date")
        # Only this class's own fields: subclasses add sorting, paging and the like.
        return " and ".join(parts), {**params, **{k: v for k in Filters.model_fields if (v := getattr(self, k))}}


class ListQuery(Filters):
    sort: Literal["newest", "oldest", "severity", "last_seen"] = "newest"
    limit: int = Field(25, ge=1, le=100)
    offset: int = Field(0, ge=0)


def load_complaint(conn, user: User, complaint_id: UUID, lock: bool = False) -> dict:
    """404 for complaints outside the caller's scope too, so their existence is not revealed."""
    scope, params = user.complaint_scope()
    found = db.row(conn, f"""select {FIELDS} from complaints c left join departments d on d.id = c.assigned_department_id
        where c.id = :id and {scope} {'for update of c' if lock else ''}""", id=complaint_id, **params)
    if found is None:
        raise HTTPException(404, "Complaint not found.")
    return found


@router.get("")
def list_complaints(user: Staff, query: Annotated[ListQuery, Query()]) -> dict:
    where, params = query.where(user)
    with db.transaction() as conn:
        items = db.rows(conn, f"""select {FIELDS} from complaints c left join departments d on d.id = c.assigned_department_id
            where {where} order by {SORTS[query.sort]} limit :limit offset :offset""",
                        **params, limit=query.limit, offset=query.offset)
        total = db.scalar(conn, f"select count(*) from complaints c where {where}", **params)
    return {"items": with_links(items, "image_url", "annotated_image_url", "resolution_image_url"), "total": total}


@router.get("/map")
def map_points(user: Staff, query: Annotated[Filters, Query()]) -> dict:
    """Light rows for the map; the popup loads the rest when a marker is opened."""
    where, params = query.where(user)
    with db.transaction() as conn:
        items = db.rows(conn, f"""select c.id, c.complaint_number, c.latitude, c.longitude, c.severity, c.status
            from complaints c where {where} order by c.created_at desc limit 5001""", **params)
    return {"items": items[:5000], "truncated": len(items) > 5000}


@router.post("", status_code=201)
def create_manually(user: Staff, background: BackgroundTasks, latitude: Coordinate, longitude: Coordinate,
                    gps_accuracy: Annotated[float, Form(ge=0, le=1000, allow_inf_nan=False)],
                    severity: Annotated[Level, Form()], image: Annotated[UploadFile, File()],
                    remarks: Annotated[str, Form(max_length=2000)] = "") -> dict:
    """A pothole an official reports by hand. No model looked at it, so its confidence is 0."""
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise HTTPException(422, "The coordinates are out of range.")
    if not user.is_manager and not user.department_id:
        raise HTTPException(403, "Your account has no department yet.")
    picture = images.open_image(images.read_upload(image))
    path = f"manual/{uuid4()}.jpg"
    get_storage().save(path, images.to_jpeg(picture))
    department = None if user.is_manager else user.department_id
    with db.transaction() as conn:
        found = db.row(conn, """insert into complaints (latitude, longitude, gps_accuracy, severity, severity_score,
              severity_reasons, severity_source, confidence, image_url, annotated_image_url, source_type,
              first_detected_at, last_detected_at, assigned_department_id)
            values (:lat, :lng, :accuracy, :severity, 0, cast(:reasons as jsonb), 'manual', 0, :path, :path, 'smartphone',
              now(), now(), :department) returning id, complaint_number""",
                       lat=latitude, lng=longitude, accuracy=gps_accuracy, severity=severity, path=path, department=department,
                       reasons=db.to_json(["Set by an official when reporting by hand."]))
        add_history(conn, found["id"], "status", new="pending", remarks=remarks or "Reported by hand.", by=user.id)
        audit(conn, user.id, "complaint.create", "complaint", found["id"])
        notify(conn, found["id"], "high_severity" if severity == "high" else "new_complaint",
               f"{found['complaint_number']}: new {severity}-severity pothole.", department_id=department, skip=user.id)
    background.add_task(fill_address, found["id"])
    return found


@router.get("/{complaint_id}")
def get_complaint(complaint_id: UUID, user: Staff) -> dict:
    with db.transaction() as conn:
        found = load_complaint(conn, user, complaint_id)
        detections = db.rows(conn, """select id, confidence, bounding_box, latitude, longitude, gps_accuracy, image_url,
              detected_at, model_version, session_id from detections
            where complaint_id = :id order by detected_at desc limit 50""", id=complaint_id)
        verifications = db.rows(conn, """select v.id, v.uploaded_image_url, v.verification_result, v.confidence, v.details,
              v.review_decision, v.remarks, v.created_at, v.reviewed_at, u.name as reviewer_name
            from repair_verifications v left join users u on u.id = v.reviewer_id
            where v.complaint_id = :id order by v.created_at desc limit 20""", id=complaint_id)
    found = with_links([found], "image_url", "annotated_image_url", "resolution_image_url")[0]
    return {**found, "allowed_statuses": allowed_transitions(found["status"], user.role),
            "detections": with_links(detections, "image_url"),
            "verifications": with_links(verifications, "uploaded_image_url")}


class ComplaintChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    severity: Level | None = None
    assigned_department_id: UUID | None = None
    remarks: str | None = Field(None, min_length=1, max_length=2000)
    # The updated_at the person was looking at, so two people cannot silently overwrite each other.
    expected_updated_at: AwareDatetime


@router.patch("/{complaint_id}")
def change_complaint(complaint_id: UUID, body: ComplaintChange, user: Staff) -> dict:
    with db.transaction() as conn:
        old = load_complaint(conn, user, complaint_id, lock=True)
        if old["updated_at"] != body.expected_updated_at:
            raise HTTPException(409, "Someone else changed this complaint. Reload it and try again.")
        number, department = old["complaint_number"], old["assigned_department_id"]
        remarks = body.remarks

        if body.assigned_department_id and body.assigned_department_id != department:
            if not user.is_manager:
                raise HTTPException(403, "Only an authority can choose the department.")
            name = db.scalar(conn, "select department_name from departments where id = :id", id=body.assigned_department_id)
            if name is None:
                raise HTTPException(422, "That department does not exist.")
            department = body.assigned_department_id
            db.run(conn, "update complaints set assigned_department_id = :d where id = :id", d=department, id=complaint_id)
            add_history(conn, complaint_id, "assignment", previous=old["department_name"], new=name, remarks=remarks, by=user.id)
            notify(conn, complaint_id, "assigned", f"{number} was assigned to {name}.", department_id=department, skip=user.id)
            remarks = None

        if body.severity and (body.severity != old["severity"] or old["severity_source"] == "estimated"):
            if not user.is_manager:
                raise HTTPException(403, "Only an authority can correct the severity.")
            db.run(conn, "update complaints set severity = :s, severity_source = 'manual' where id = :id",
                   s=body.severity, id=complaint_id)
            add_history(conn, complaint_id, "severity", previous=old["severity"], new=body.severity, remarks=remarks, by=user.id)
            remarks = None

        if body.status and body.status != old["status"]:
            if error := transition_error(old["status"], body.status, user.role, department is not None):
                raise HTTPException(*error)
            if body.status == "rejected" and not body.remarks:
                raise HTTPException(422, "Say why the complaint is rejected.")
            db.run(conn, """update complaints set status = :s,
                resolved_at = case when :s = 'resolved' then now() end,
                reopen_count = reopen_count + case when :s = 'reopened' then 1 else 0 end where id = :id""",
                   s=body.status, id=complaint_id)
            add_history(conn, complaint_id, "status", previous=old["status"], new=body.status, remarks=remarks, by=user.id)
            remarks = None
            if body.status in ("resolved", "reopened"):
                notify(conn, complaint_id, body.status, f"{number} was {body.status}.", department_id=department, skip=user.id)

        if remarks:
            add_history(conn, complaint_id, "remark", remarks=remarks, by=user.id)
        db.run(conn, "update complaints set updated_at = now() where id = :id", id=complaint_id)  # a remark counts as a change
        audit(conn, user.id, "complaint.update", "complaint", complaint_id,
              **body.model_dump(exclude_none=True, exclude={"expected_updated_at", "remarks"}))
    return get_complaint(complaint_id, user)


@router.get("/{complaint_id}/history")
def get_history(complaint_id: UUID, user: Staff) -> dict:
    with db.transaction() as conn:
        load_complaint(conn, user, complaint_id)
        items = db.rows(conn, """select h.id, h.event_type, h.previous_status, h.new_status, h.remarks, h.created_at,
              coalesce(u.name, case when h.updated_by is null then 'System' end) as updated_by_name
            from complaint_history h left join users u on u.id = h.updated_by
            where h.complaint_id = :id order by h.created_at, h.id""", id=complaint_id)
    return {"items": items}
