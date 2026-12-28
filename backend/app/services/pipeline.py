"""One camera frame in; at most one new or updated complaint per pothole out."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import Connection

from app.complaints.matching import Candidate, choose_match, hash_similarity
from app.complaints.severity import Severity, SeverityConfig, estimate_severity
from app.core import db
from app.core.config import Settings, get_settings
from app.core.security import User
from app.ml.detector import Detection, Detector
from app.ml.second_look import Look, SecondLook
from app.ml.tracking import Track, update_tracks
from app.services import images
from app.services.events import add_history, notify
from app.services.storage import get_storage

DEDUPE_LOCK = 727402
# Stored as the model version of what the second model found by itself
CLOSE_UP, CLOSE_UP_NO_OUTLINE = "clip-close-up", "clip-close-up-no-outline"
# A person sent the picture although the models saw nothing in it
BY_PERSON, NOT_RECOGNISED = "sent-by-a-person", "not recognised"


@dataclass(frozen=True)
class Frame:
    client_frame_id: UUID
    captured_at: datetime
    latitude: float
    longitude: float
    gps_accuracy: float
    gps_fixed_at: datetime  # when the phone measured this position
    data: bytes


def check_times(frame: Frame, settings: Settings) -> None:
    now = datetime.now(UTC)
    if frame.captured_at > now + timedelta(seconds=settings.max_clock_skew_s):
        raise HTTPException(422, "captured_at is in the future. Check the phone's clock.")
    if frame.captured_at < now - timedelta(days=settings.max_frame_age_days):
        raise HTTPException(422, f"The frame is older than {settings.max_frame_age_days} days.")


def location_problem(frame: Frame, settings: Settings) -> str | None:
    if frame.gps_accuracy > settings.max_gps_accuracy_m:
        return f"GPS is only accurate to {frame.gps_accuracy:.0f} m; {settings.max_gps_accuracy_m:.0f} m is needed."
    age = abs((frame.captured_at - frame.gps_fixed_at).total_seconds())
    if age > settings.max_gps_age_s:
        return f"The GPS position was taken {age:.0f} s away from the picture."
    if frame.latitude == 0 and frame.longitude == 0:
        return "The phone has no GPS position."
    return None


def process_frame(user: User, session_id: UUID, frame: Frame, detector: Detector,
                  second_look: SecondLook | None = None) -> tuple[dict, list[str]]:
    """(answer for the phone, ids of complaints that need an address)."""
    settings = get_settings()
    check_times(frame, settings)
    with db.transaction() as conn:
        session = load_session(conn, user, session_id, frame)
        if earlier := earlier_answer(conn, session_id, frame.client_frame_id):
            return earlier, []

    image = images.open_image(frame.data)
    frame_hash = images.difference_hash(image)
    # A parked camera sends the same picture again and again. Skip it, unless a pothole is still
    # waiting for its confirming frame.
    waiting = any(t["complaint_id"] is None for t in session["tracker_state"])
    if session["last_frame_hash"] and not waiting:
        limit = 1 - settings.duplicate_frame_bits / 64
        if hash_similarity(session["last_frame_hash"], frame_hash) >= limit:
            return answer("duplicate_frame", "Same picture as the last one.", []), []

    found, version = detector.detect(image), detector.version
    problem = location_problem(frame, settings)
    looks: list[Look | None] = [None] * len(found)
    if second_look and not problem:
        if found:
            looks = second_look.look(image, found)
        elif session["source_type"] == "smartphone":
            found, looks, version = find_close_up(image, detector, second_look, settings)
    if found and not problem:
        # Before the transaction, so no database lock waits on the network.
        path = f"detections/{session_id}/{frame.client_frame_id}"
        get_storage().save(f"{path}.jpg", images.to_jpeg(image))
        get_storage().save(f"{path}-boxes.jpg", images.to_jpeg(images.annotate(image, found)))

    with db.transaction() as conn:
        # Locks the session: two frames of one phone are applied one after the other.
        session = load_session(conn, user, session_id, frame, lock=True)
        if earlier := earlier_answer(conn, session_id, frame.client_frame_id):
            return earlier, []
        reports: list[dict] = []
        if problem and found:
            result = answer("location_rejected", problem, found)
        elif not found:
            result = answer("no_pothole", problem, [])
        else:
            reports = record(conn, session, frame, image, found, looks, version, settings)
            result = answer("reported" if reports else "candidate", None, found, reports)
        db.run(conn, "update monitoring_sessions set frames_processed = frames_processed + 1, last_frame_hash = :hash where id = :id",
               id=session_id, hash=frame_hash)
        db.run(conn, "insert into processed_frames (session_id, client_frame_id, result) values (:s, :f, cast(:r as jsonb))",
               s=session_id, f=frame.client_frame_id, r=db.to_json(result))
    return result, [r["complaint_id"] for r in reports if r["needs_address"]]


def process_report(user: User, report_id: UUID, pictures: list[bytes], latitude: float, longitude: float, gps_accuracy: float,
                   located_at: datetime, detector: Detector, second_look: SecondLook | None, send_anyway: bool,
                   sent_from: str) -> tuple[dict, list[str]]:
    """Pictures a person sent on purpose, all of one place. That intent stands in for the second sighting.

    Nothing is stored unless a complaint comes out of it.
    """
    s = get_settings()
    frame = Frame(report_id, located_at, latitude, longitude, gps_accuracy, located_at, b"")
    check_times(frame, s)
    if problem := location_problem(frame, s):
        raise HTTPException(422, problem)
    with db.transaction() as conn:
        if earlier := earlier_report(conn, user, report_id):
            return earlier, []

    opened = [images.open_image(p) for p in pictures]
    image, found, looks, version = opened[0], [], [], detector.version
    for candidate in opened:
        boxes, seen_by = detector.detect(candidate), detector.version
        opinions: list[Look | None] = [None] * len(boxes)
        if second_look and boxes:
            opinions = second_look.look(candidate, boxes)
        elif second_look:
            boxes, opinions, seen_by = find_close_up(candidate, detector, second_look, s)
        if boxes and (not found or boxes[0].confidence > found[0].confidence):
            image, found, looks, version = candidate, boxes, opinions, seen_by
    if not found:
        if not send_anyway:
            return answer("no_pothole", None, []), []
        found, looks, version = [Detection((0.0, 0.0, 1.0, 1.0), 0.0)], [None], BY_PERSON

    path = f"detections/{report_id}/{report_id}"
    get_storage().save(f"{path}.jpg", images.to_jpeg(image))
    get_storage().save(f"{path}-boxes.jpg", images.to_jpeg(image if version == BY_PERSON else images.annotate(image, found)))
    with db.transaction() as conn:
        # A second copy of the same upload waits here, then finds the first one's answer.
        created = db.row(conn, """insert into monitoring_sessions
                (id, user_id, source_type, device_identifier, session_status, started_at, ended_at, frames_processed)
            values (:id, :user, 'smartphone', :sent_from, 'ended', :at, :at, :pictures) on conflict (id) do nothing returning id""",
                         id=report_id, user=user.id, sent_from=sent_from, at=located_at, pictures=len(pictures))
        if not created:
            if earlier := earlier_report(conn, user, report_id):
                return earlier, []
            raise HTTPException(409, "Use a new report id.")
        session = load_session(conn, user, report_id, frame, lock=True)
        reports = record(conn, session, frame, image, found, looks, version, s.model_copy(update={"confirm_hits": 1}))
        result = answer("reported", None, found, reports)
        db.run(conn, "insert into processed_frames (session_id, client_frame_id, result) values (:s, :s, cast(:r as jsonb))",
               s=report_id, r=db.to_json(result))
    return result, [r["complaint_id"] for r in reports if r["needs_address"]]


def earlier_report(conn: Connection, user: User, report_id: UUID) -> dict | None:
    return db.scalar(conn, """select f.result from processed_frames f join monitoring_sessions s on s.id = f.session_id
        where f.session_id = :id and f.client_frame_id = :id and s.user_id = :user""", id=report_id, user=user.id)


def find_close_up(image, detector: Detector, second_look: SecondLook, s: Settings) -> tuple[list[Detection], list[Look | None], str]:
    """A pothole that fills the picture, which the detector does not recognise."""
    look, view = second_look.close_up(image)
    if look.pothole_score < s.close_up_score:
        return [], [], detector.version
    score = round(look.pothole_score, 4)
    if outlines := detector.detect(image, s.close_up_outline):
        return [Detection(outlines[0].box, score)], [look], CLOSE_UP
    return [Detection(view, score)], [look], CLOSE_UP_NO_OUTLINE


def answer(status: str, message: str | None, found: list[Detection], reports: list[dict] | None = None) -> dict:
    return {
        "status": status,
        "message": message,
        "detections": [{"box": list(d.box), "confidence": d.confidence, "label": d.label} for d in found],
        "reports": [{k: r[k] for k in ("complaint_id", "complaint_number", "severity", "is_new")} for r in reports or []],
    }


def earlier_answer(conn: Connection, session_id: UUID, frame_id: UUID) -> dict | None:
    return db.scalar(conn, "select result from processed_frames where session_id = :s and client_frame_id = :f",
                     s=session_id, f=frame_id)


def load_session(conn: Connection, user: User, session_id: UUID, frame: Frame, lock: bool = False) -> dict:
    session = db.row(conn, f"""select id, source_type, started_at, ended_at, tracker_state, last_frame_hash
        from monitoring_sessions where id = :id and user_id = :user {'for update' if lock else ''}""",
                     id=session_id, user=user.id)
    if session is None:
        raise HTTPException(404, "Monitoring session not found.")
    # Frames queued offline may arrive after the session ended, but must have been taken during it.
    margin = timedelta(seconds=get_settings().max_clock_skew_s)
    if frame.captured_at < session["started_at"] - margin or (
            session["ended_at"] and frame.captured_at > session["ended_at"] + margin):
        raise HTTPException(409, "The frame was not captured during this session.")
    return session


def record(conn: Connection, session: dict, frame: Frame, image, found: list[Detection],
           looks: list[Look | None], model_version: str, s: Settings) -> list[dict]:
    tracks, matched = update_tracks(
        [Track.from_dict(t) for t in session["tracker_state"]], [(d.box, d.confidence) for d in found],
        frame.captured_at.timestamp(), frame.latitude, frame.longitude, max_gap_s=s.track_max_gap_s,
        max_move_m=s.track_max_move_m, min_iou=s.track_min_iou, max_centre_distance=s.track_max_centre_distance)

    reports = []
    for index, (detection, track, look) in enumerate(zip(found, matched, looks, strict=True)):
        db.run(conn, """insert into detections (session_id, client_frame_id, box_index, track_id, complaint_id, model_version,
                 confidence, bounding_box, latitude, longitude, gps_accuracy, gps_fixed_at, image_url, image_hash,
                 pothole_score, looks_like, detected_at)
               values (:session_id, :frame_id, :box_index, :track_id, :complaint_id, :model_version, :confidence,
                 cast(:box as jsonb), :latitude, :longitude, :gps_accuracy, :gps_fixed_at, :image_url, :image_hash,
                 :pothole_score, :looks_like, :detected_at)""",
               session_id=session["id"], frame_id=frame.client_frame_id, box_index=index, track_id=track.id,
               complaint_id=track.complaint_id, model_version=model_version, confidence=detection.confidence,
               box=db.to_json(detection.box), latitude=frame.latitude, longitude=frame.longitude,
               gps_accuracy=frame.gps_accuracy, gps_fixed_at=frame.gps_fixed_at,
               image_url=f"detections/{session['id']}/{frame.client_frame_id}.jpg",
               image_hash=images.difference_hash(images.crop(image, detection.box)),
               pothole_score=look and look.pothole_score, looks_like=look and look.looks_like, detected_at=frame.captured_at)
        if track.complaint_id:
            # Already reported from this drive past: keep the evidence, do not count it again.
            db.run(conn, "update complaints set last_detected_at = greatest(last_detected_at, :at) where id = :id",
                   id=track.complaint_id, at=frame.captured_at)
        elif track.hits >= s.confirm_hits:
            report = report_track(conn, session, track, s)
            track.complaint_id = str(report["complaint_id"])
            reports.append(report)

    db.run(conn, "update monitoring_sessions set tracker_state = cast(:t as jsonb) where id = :id",
           id=session["id"], t=db.to_json([t.to_dict() for t in tracks]))
    return reports


def report_track(conn: Connection, session: dict, track: Track, s: Settings) -> dict:
    """Turn a confirmed track into a new complaint, or add it to the one it matches."""
    best = db.row(conn, """
        select *, min(detected_at) over () as first_at, max(detected_at) over () as last_at
        from detections where track_id = :id order by confidence desc, gps_accuracy, detected_at limit 1""", id=track.id)
    by_person = best["model_version"] == BY_PERSON
    if by_person:
        severity = Severity("medium", s.severity_medium_score, [
            "A person sent this picture. The models saw no pothole in it.", "Medium until an official sets it."])
    elif best["model_version"] == CLOSE_UP_NO_OUTLINE:
        severity = Severity("medium", s.severity_medium_score, [
            "The picture shows a pothole, but not where its edges are, so its size is unknown.",
            f"Model confidence is {best['confidence']:.0%}.", "Medium until an official sets it."])
    else:
        severity = estimate_severity(tuple(best["bounding_box"]), best["confidence"], SeverityConfig(
            s.severity_medium_score, s.severity_high_score, s.severity_full_area, s.severity_full_width))

    # Judged on the picture staff will see: the most confident one.
    score = best["pothole_score"]
    doubt = NOT_RECOGNISED if by_person else best["looks_like"] if score is not None and score < s.doubt_below else None

    # Two phones passing at the same moment must not both decide "this is new".
    db.run(conn, "select pg_advisory_xact_lock(:key)", key=DEDUPE_LOCK)
    exclude = {str(r["complaint_id"]) for r in db.rows(conn, """select distinct complaint_id from detections
        where track_id = any(cast(:ids as uuid[])) and complaint_id is not null""", ids=track.seen_with)}
    candidates = [Candidate(str(r["id"]), r["distance"], r["gps_accuracy"], r["status"], r["resolved_at"], r["image_hash"])
                  for r in db.rows(conn, """
        select id, st_distance(geog, p.point) as distance, gps_accuracy, status, resolved_at, image_hash
        from complaints, (select st_setsrid(st_makepoint(:lng, :lat), 4326)::geography as point) p
        where st_dwithin(geog, p.point, :radius) order by distance limit 50""",
                                   lat=best["latitude"], lng=best["longitude"], radius=s.duplicate_search_radius_m)]
    match = choose_match(candidates, gps_accuracy=best["gps_accuracy"], detected_at=best["detected_at"],
                         image_hash=best["image_hash"], exclude=exclude, sure_radius_m=s.duplicate_sure_radius_m,
                         search_radius_m=s.duplicate_search_radius_m, min_similarity=s.duplicate_image_similarity)

    if match:
        complaint, needs_address = add_to_complaint(conn, match.complaint_id, best, severity, doubt, match.reopen, match.reason)
    else:
        complaint, needs_address = create_complaint(conn, session, best, severity, doubt), True
    db.run(conn, "update detections set complaint_id = :c where track_id = :t", c=complaint["id"], t=track.id)
    return {"complaint_id": str(complaint["id"]), "complaint_number": complaint["complaint_number"],
            "severity": complaint["severity"], "is_new": match is None, "needs_address": needs_address}


def create_complaint(conn: Connection, session: dict, best: dict, severity, doubt: str | None) -> dict:
    complaint = db.row(conn, """
        insert into complaints (latitude, longitude, gps_accuracy, severity, severity_score, severity_reasons, confidence, doubt,
          image_url, annotated_image_url, image_hash, source_type, first_detected_at, last_detected_at)
        values (:latitude, :longitude, :gps_accuracy, :severity, :score, cast(:reasons as jsonb), :confidence, :doubt,
          :image_url, :annotated, :image_hash, :source_type, :first_at, :last_at)
        returning id, complaint_number, severity""",
                       latitude=best["latitude"], longitude=best["longitude"], gps_accuracy=best["gps_accuracy"],
                       severity=severity.level, score=severity.score, reasons=db.to_json(severity.reasons),
                       confidence=best["confidence"], doubt=doubt, image_url=best["image_url"], annotated=boxes_path(best["image_url"]),
                       image_hash=best["image_hash"], source_type=session["source_type"],
                       first_at=best["first_at"], last_at=best["last_at"])
    add_history(conn, complaint["id"], "status", new="pending",
                remarks="Sent by a person. The models saw no pothole in the picture." if doubt == NOT_RECOGNISED
                else "Created automatically from a confirmed detection.")
    if doubt:
        notify(conn, complaint["id"], "new_complaint", f"{complaint['complaint_number']}: doubtful, "
               + ("no pothole was recognised." if doubt == NOT_RECOGNISED else f"it may be {doubt}."))
        return complaint
    high = severity.level == "high"
    notify(conn, complaint["id"], "high_severity" if high else "new_complaint",
           f"{complaint['complaint_number']}: new {severity.level}-severity pothole.")
    return complaint


def add_to_complaint(conn: Connection, complaint_id: str, best: dict, severity, doubt: str | None,
                     reopen: bool, reason: str) -> tuple[dict, bool]:
    old = db.row(conn, "select * from complaints where id = :id for update", id=complaint_id)
    # Worse than before raises the estimate. An official's correction is never overwritten.
    worse = old["severity_source"] == "estimated" and severity.score > old["severity_score"]
    # After a reopening the old photo shows the road before its repair, so the new one takes over.
    new_photo = reopen or best["confidence"] > old["confidence"]
    better_fix = best["gps_accuracy"] < old["gps_accuracy"]
    source = best if new_photo else old
    # One convincing sighting settles the doubt; a doubtful one never casts it on a convincing complaint.
    doubt = doubt if reopen else old["doubt"] and doubt
    place = best if better_fix else old
    complaint = db.row(conn, """
        update complaints set detection_count = detection_count + 1,
          first_detected_at = least(first_detected_at, :first_at),
          last_detected_at = greatest(last_detected_at, :last_at),
          severity = :severity, severity_score = :score, severity_reasons = cast(:reasons as jsonb),
          confidence = :confidence, doubt = :doubt, image_url = :image_url, annotated_image_url = :annotated, image_hash = :image_hash,
          latitude = :latitude, longitude = :longitude, gps_accuracy = :gps_accuracy,
          geocode_status = case when :moved then 'pending' else geocode_status end,
          status = case when :reopen then 'reopened' else status end,
          resolved_at = case when :reopen then null else resolved_at end,
          reopen_count = reopen_count + case when :reopen then 1 else 0 end
        where id = :id returning id, complaint_number, severity, assigned_department_id""",
                       id=complaint_id, first_at=best["first_at"], last_at=best["last_at"], reopen=reopen, moved=better_fix,
                       severity=severity.level if worse else old["severity"],
                       score=severity.score if worse else old["severity_score"],
                       reasons=db.to_json(severity.reasons if worse else old["severity_reasons"]),
                       confidence=source["confidence"], doubt=doubt, image_url=source["image_url"],
                       annotated=boxes_path(best["image_url"]) if new_photo else old["annotated_image_url"],
                       image_hash=source["image_hash"], latitude=place["latitude"], longitude=place["longitude"],
                       gps_accuracy=place["gps_accuracy"])
    if reopen:
        add_history(conn, complaint_id, "status", previous="resolved", new="reopened",
                    remarks=f"Detected again after the repair: {reason}.")
        notify(conn, complaint_id, "reopened", f"{complaint['complaint_number']}: pothole seen again after its repair.",
               department_id=complaint["assigned_department_id"])
    return complaint, better_fix


def boxes_path(image_url: str) -> str:
    return image_url.removesuffix(".jpg") + "-boxes.jpg"
