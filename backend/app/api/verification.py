"""After-repair pictures: the machine gives an opinion, a person decides."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.api.complaints import load_complaint
from app.api.monitoring import get_detector
from app.core import db
from app.core.security import Manager, Staff
from app.ml.detector import Detector
from app.services import images
from app.services.events import add_history, audit, notify
from app.services.storage import get_storage, with_links
from app.verification.compare import verify_repair

router = APIRouter(prefix="/api/verification", tags=["repair verification"])


@router.post("/upload", status_code=201)
def upload(user: Staff, complaint_id: Annotated[UUID, Form()], image: Annotated[UploadFile, File()],
           detector: Annotated[Detector, Depends(get_detector)]) -> dict:
    with db.transaction() as conn:
        complaint = load_complaint(conn, user, complaint_id)
    if complaint["status"] != "resolved":
        raise HTTPException(409, "Mark the complaint as resolved first.")
    after = images.open_image(images.read_upload(image))
    outcome = verify_repair(images.open_image(get_storage().load(complaint["image_url"])), after, detector)
    path = f"repairs/{complaint_id}/{uuid4()}.jpg"
    get_storage().save(path, images.to_jpeg(after))
    with db.transaction() as conn:
        saved = db.row(conn, """insert into repair_verifications (complaint_id, uploaded_image_url, verification_result,
              confidence, details, uploaded_by) values (:c, :path, :result, :confidence, cast(:details as jsonb), :user)
            returning id, complaint_id, uploaded_image_url, verification_result, confidence, details, created_at""",
                       c=complaint_id, path=path, result=outcome["result"], confidence=outcome["confidence"],
                       details=db.to_json(outcome["details"]), user=user.id)
        db.run(conn, "update complaints set resolution_image_url = :path where id = :id", path=path, id=complaint_id)
        audit(conn, user.id, "verification.upload", "complaint", complaint_id, result=outcome["result"])
        if outcome["result"] == "pothole_visible":
            notify(conn, complaint_id, "verification_failed",
                   f"{complaint['complaint_number']}: a pothole is still visible after the repair.",
                   department_id=complaint["assigned_department_id"])
    return with_links([saved], "uploaded_image_url")[0]


class Review(BaseModel):
    decision: Literal["confirmed_repaired", "not_repaired"]
    remarks: str | None = Field(None, max_length=2000)


@router.post("/{verification_id}/review")
def review(verification_id: UUID, body: Review, user: Manager) -> dict:
    """Not repaired reopens the complaint."""
    with db.transaction() as conn:
        found = db.row(conn, "select complaint_id, review_decision from repair_verifications where id = :id for update",
                       id=verification_id)
        if found is None:
            raise HTTPException(404, "Verification not found.")
        if found["review_decision"]:
            raise HTTPException(409, "This picture was already reviewed.")
        complaint = load_complaint(conn, user, found["complaint_id"], lock=True)
        db.run(conn, """update repair_verifications set review_decision = :decision, reviewer_id = :user,
            reviewed_at = now(), remarks = :remarks where id = :id""",
               decision=body.decision, user=user.id, remarks=body.remarks, id=verification_id)
        reopened = body.decision == "not_repaired" and complaint["status"] == "resolved"
        if reopened:
            db.run(conn, """update complaints set status = 'reopened', resolved_at = null,
                reopen_count = reopen_count + 1 where id = :id""", id=complaint["id"])
            add_history(conn, complaint["id"], "status", previous="resolved", new="reopened",
                        remarks=body.remarks or "The repair was not confirmed.", by=user.id)
            notify(conn, complaint["id"], "reopened", f"{complaint['complaint_number']} was reopened: not repaired.",
                   department_id=complaint["assigned_department_id"], skip=user.id)
        else:
            add_history(conn, complaint["id"], "remark", by=user.id,
                        remarks=f"Repair review: {body.decision.replace('_', ' ')}. {body.remarks or ''}".strip())
        audit(conn, user.id, "verification.review", "complaint", complaint["id"], decision=body.decision)
    return {"decision": body.decision, "complaint_reopened": reopened}
