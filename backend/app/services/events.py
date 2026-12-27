"""History, audit and notifications, written in the same transaction as the change they describe.

Notifications are in-app for now. E-mail, SMS or push would read the same rows.
"""

from uuid import UUID

from sqlalchemy import Connection

from app.core import db
from app.core.observability import request_id


def add_history(conn: Connection, complaint_id: UUID | str, event_type: str, *, previous: str | None = None,
                new: str | None = None, remarks: str | None = None, by: UUID | None = None) -> None:
    db.run(conn, """insert into complaint_history (complaint_id, event_type, previous_status, new_status, remarks, updated_by)
           values (:complaint_id, :event_type, :previous, :new, :remarks, :by)""",
           complaint_id=complaint_id, event_type=event_type, previous=previous, new=new, remarks=remarks, by=by)


def audit(conn: Connection, actor: UUID, action: str, target_type: str, target_id: object, **details: object) -> None:
    db.run(conn, """insert into audit_log (actor_id, action, target_type, target_id, details, request_id)
           values (:actor, :action, :target_type, :target_id, cast(:details as jsonb), :request_id)""",
           actor=actor, action=action, target_type=target_type, target_id=str(target_id),
           details=db.to_json(details), request_id=request_id.get())


def notify(conn: Connection, complaint_id: UUID | str, kind: str, message: str, *,
           department_id: UUID | None = None, skip: UUID | None = None) -> None:
    """Tell every manager, and the officers of the complaint's department."""
    db.run(conn, """insert into notifications (user_id, complaint_id, notification_type, message)
           select id, :complaint_id, :kind, :message from users
           where is_active and id is distinct from cast(:skip as uuid)
             and (role in ('super_admin', 'municipal_authority')
                  or (role = 'department_officer' and department_id = cast(:department_id as uuid)))""",
           complaint_id=complaint_id, kind=kind, message=message, department_id=department_id, skip=skip)
