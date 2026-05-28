from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import CurrentUser, require_role
from app.models.event import SourcingEvent
from app.schemas.audit import AuditLogEntryResponse
from app.services import audit_service

router = APIRouter(tags=["Audit"])


@router.get("/events/{event_id}/audit-log", response_model=list[AuditLogEntryResponse])
def get_audit_log(
    event_id: UUID,
    actor: CurrentUser = Depends(require_role("buyer", "admin")),
    db: Session = Depends(get_db),
) -> list[AuditLogEntryResponse]:
    # Buyers may only audit their own events; admins see everything
    if actor.is_buyer():
        event = db.get(SourcingEvent, event_id)
        if event is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
        if event.created_by != actor.sub:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    logs = audit_service.get_event_audit_log(db, event_id)
    return [AuditLogEntryResponse.model_validate(log) for log in logs]
