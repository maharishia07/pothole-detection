"""A photo, or pictures from a video, that a person sends on purpose."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import AwareDatetime

from app.api.monitoring import Second, get_detector
from app.core.config import get_settings
from app.core.ratelimit import check_rate
from app.core.security import CurrentUser
from app.gps.geocode import fill_address
from app.ml.detector import Detector
from app.services.images import read_upload
from app.services.pipeline import process_report

router = APIRouter(tags=["reports"])


@router.post("/api/reports")
def send_report(user: CurrentUser, background: BackgroundTasks, detector: Annotated[Detector, Depends(get_detector)],
                second_look: Second, report_id: Annotated[UUID, Form()], images: Annotated[list[UploadFile], File()],
                latitude: Annotated[float, Form(ge=-90, le=90, allow_inf_nan=False)],
                longitude: Annotated[float, Form(ge=-180, le=180, allow_inf_nan=False)],
                gps_accuracy: Annotated[float, Form(ge=0, le=100_000, allow_inf_nan=False)],
                located_at: Annotated[AwareDatetime, Form()], send_anyway: Annotated[bool, Form()] = False,
                sent_from: Annotated[Literal["website", "phone-app"], Form()] = "website") -> dict:
    """`images` all show the same place. `report_id` makes a repeated upload harmless.

    The position is measured when the picture is taken, at `located_at`; the upload may come days later from elsewhere.
    """
    s = get_settings()
    check_rate(f"reports:{user.id}", s.rate_reports_per_min)
    if not 1 <= len(images) <= s.max_report_images:
        raise HTTPException(422, f"Send 1 to {s.max_report_images} pictures.")
    result, need_address = process_report(user, report_id, [read_upload(i) for i in images], latitude, longitude, gps_accuracy,
                                          located_at, detector, second_look, send_anyway, sent_from)
    for complaint_id in need_address:
        background.add_task(fill_address, complaint_id)
    return result
