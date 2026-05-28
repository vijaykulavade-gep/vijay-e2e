"""Append-only audit log writer and reader.

Every state-changing operation in the service layer calls log() so that
all actions are traceable with actor identity, role, correlation ID, and
a JSON payload capturing relevant context at the time of the action.

Intentionally does NOT commit — the caller commits so the audit entry
is always atomic with the operation it records.
"""

import json
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser
from app.middleware.correlation_id import get_correlation_id
from app.models.audit_log import AuditAction, EventAuditLog


def get_event_audit_log(db: Session, event_id: UUID) -> list[EventAuditLog]:
    """Return all audit entries for an event, newest first."""
    return list(
        db.scalars(
            select(EventAuditLog)
            .where(EventAuditLog.event_id == event_id)
            .order_by(EventAuditLog.performed_at.desc())
        ).all()
    )


def log(
    db: Session,
    event_id: UUID,
    action: AuditAction,
    actor: CurrentUser,
    payload: dict[str, Any] | None = None,
) -> None:
    """Insert one audit-log row.  Must be called inside an open transaction."""
    entry = EventAuditLog(
        event_id=event_id,
        action=action.value,
        actor_id=actor.sub,
        actor_role=actor.roles[0] if actor.roles else "unknown",
        payload=json.dumps(payload, default=str) if payload is not None else None,
        performed_at=datetime.now(timezone.utc),
        correlation_id=get_correlation_id(),
    )
    db.add(entry)
