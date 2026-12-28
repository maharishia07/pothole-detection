"""Monitoring sessions and the camera frames sent during them."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter, ValidationError

from app.core import db
from app.core.config import get_settings
from app.core.ratelimit import check_rate
from app.core.security import CurrentUser, User
from app.gps.geocode import fill_address
from app.ml.detector import Detector
from app.ml.second_look import SecondLook
from app.services.images import read_upload
from app.services.pipeline import Frame, process_frame
from app.services.storage import with_links

router = APIRouter(tags=["monitoring"])


def get_detector(request: Request) -> Detector:
    detector = getattr(request.app.state, "detector", None)
    if detector is None:
        raise HTTPException(503, "The detection model is not loaded.")
    return detector


def get_second_look(request: Request) -> SecondLook | None:
    return getattr(request.app.state, "second_look", None)


Second = Annotated[SecondLook | None, Depends(get_second_look)]


class StartSession(BaseModel):
    # The phone picks the id, so a session can start offline and be sent later, or sent twice.
    id: UUID = Field(default_factory=uuid4)
    source_type: Literal["smartphone", "vehicle"]
    device_identifier: str = Field(min_length=1, max_length=200)
    started_at: AwareDatetime | None = None


class StopSession(BaseModel):
    id: UUID
    ended_at: AwareDatetime | None = None


def check_client_time(at: datetime) -> datetime:
    settings, now = get_settings(), datetime.now(UTC)
    if at > now + timedelta(seconds=settings.max_clock_skew_s) or at < now - timedelta(days=settings.max_frame_age_days):
        raise HTTPException(422, "The time is out of range. Check the phone's clock.")
    return at


SESSION_FIELDS = "id, source_type, device_identifier, session_status, started_at, ended_at, frames_processed"


@router.post("/api/sessions/start", status_code=201)
def start_session(body: StartSession, user: CurrentUser) -> dict:
    started = check_client_time(body.started_at) if body.started_at else datetime.now(UTC)
    with db.transaction() as conn:
        db.run(conn, """insert into monitoring_sessions (id, user_id, source_type, device_identifier, started_at)
               values (:id, :user, :source, :device, :started) on conflict (id) do nothing""",
               id=body.id, user=user.id, source=body.source_type, device=body.device_identifier, started=started)
        session = db.row(conn, f"select {SESSION_FIELDS} from monitoring_sessions where id = :id and user_id = :user",
                         id=body.id, user=user.id)
    if session is None:  # the id belongs to someone else
        raise HTTPException(409, "Use a new session id.")
    return session


@router.post("/api/sessions/stop")
def stop_session(body: StopSession, user: CurrentUser) -> dict:
    ended = check_client_time(body.ended_at) if body.ended_at else datetime.now(UTC)
    with db.transaction() as conn:
        session = db.row(conn, f"""update monitoring_sessions set session_status = 'ended',
            ended_at = coalesce(ended_at, greatest(cast(:ended as timestamptz), started_at))
            where id = :id and user_id = :user returning {SESSION_FIELDS}""", id=body.id, user=user.id, ended=ended)
    if session is None:
        raise HTTPException(404, "Monitoring session not found.")
    return session


@router.get("/api/sessions")
def list_sessions(user: CurrentUser, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                  offset: Annotated[int, Query(ge=0)] = 0) -> dict:
    with db.transaction() as conn:
        items = db.rows(conn, f"""select {SESSION_FIELDS},
              (select count(distinct complaint_id) from detections d where d.session_id = s.id) as potholes_reported
            from monitoring_sessions s where user_id = :user order by started_at desc limit :limit offset :offset""",
                        user=user.id, limit=limit, offset=offset)
        total = db.scalar(conn, "select count(*) from monitoring_sessions where user_id = :user", user=user.id)
    return {"items": items, "total": total}


class FrameInfo(BaseModel):
    client_frame_id: UUID
    captured_at: AwareDatetime
    latitude: float = Field(ge=-90, le=90, allow_inf_nan=False)
    longitude: float = Field(ge=-180, le=180, allow_inf_nan=False)
    gps_accuracy: float = Field(ge=0, le=100_000, allow_inf_nan=False)
    gps_fixed_at: AwareDatetime


def analyze_one(user: User, session_id: UUID, info: FrameInfo, image: UploadFile, detector: Detector,
                second_look: SecondLook | None, background: BackgroundTasks) -> dict:
    result, need_address = process_frame(user, session_id, Frame(**info.model_dump(), data=read_upload(image)), detector,
                                         second_look)
    for complaint_id in need_address:
        background.add_task(fill_address, complaint_id)
    return result


@router.post("/api/detections/analyze")
def analyze(user: CurrentUser, background: BackgroundTasks, detector: Annotated[Detector, Depends(get_detector)],
            second_look: Second, session_id: Annotated[UUID, Form()], frame: Annotated[str, Form(max_length=2000)],
            image: Annotated[UploadFile, File()]) -> dict:
    """`frame` is the JSON of FrameInfo."""
    check_rate(f"frames:{user.id}", get_settings().rate_frames_per_min)
    return analyze_one(user, session_id, parse(TypeAdapter(FrameInfo), frame), image, detector, second_look, background)


@router.post("/api/detections/batch")
def analyze_batch(user: CurrentUser, background: BackgroundTasks, detector: Annotated[Detector, Depends(get_detector)],
                  second_look: Second, session_id: Annotated[UUID, Form()], frames: Annotated[str, Form(max_length=40_000)],
                  images: Annotated[list[UploadFile], File()]) -> dict:
    """Frames queued offline. Each gets its own answer, so one bad frame does not hold up the rest."""
    infos = parse(TypeAdapter(list[FrameInfo]), frames)
    if len(infos) != len(images):
        raise HTTPException(422, "Send one image for each frame.")
    if not 1 <= len(infos) <= get_settings().max_batch_frames:
        raise HTTPException(422, f"Send 1 to {get_settings().max_batch_frames} frames at a time.")
    check_rate(f"frames:{user.id}", get_settings().rate_frames_per_min, cost=len(infos))
    results = []
    # Oldest first: confirmation works on the order things were seen, not the order they arrived.
    for info, image in sorted(zip(infos, images, strict=True), key=lambda pair: pair[0].captured_at):
        try:
            results.append({"client_frame_id": info.client_frame_id, "ok": True,
                            "result": analyze_one(user, session_id, info, image, detector, second_look, background)})
        except HTTPException as error:
            if error.status_code >= 500:
                raise
            results.append({"client_frame_id": info.client_frame_id, "ok": False,
                            "status": error.status_code, "error": error.detail})
    return {"results": results}


def parse(adapter: TypeAdapter, text: str):
    try:
        return adapter.validate_json(text)
    except ValidationError as error:
        raise HTTPException(422, [{"loc": ["body", *e["loc"]], "msg": e["msg"]} for e in error.errors()]) from error


@router.get("/api/detections/recent")
def recent_detections(user: CurrentUser, limit: Annotated[int, Query(ge=1, le=50)] = 20) -> dict:
    """The caller's own detections; managers see everyone's."""
    with db.transaction() as conn:
        items = db.rows(conn, """select d.id, d.session_id, d.complaint_id, c.complaint_number, d.confidence, d.bounding_box,
              d.latitude, d.longitude, d.gps_accuracy, d.image_url, d.detected_at, d.model_version
            from detections d join monitoring_sessions s on s.id = d.session_id left join complaints c on c.id = d.complaint_id
            where :everyone or s.user_id = :user order by d.detected_at desc limit :limit""",
                        everyone=user.is_manager, user=user.id, limit=limit)
    return {"items": with_links(items, "image_url")}
