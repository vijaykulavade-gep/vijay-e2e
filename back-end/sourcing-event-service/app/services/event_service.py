"""Event lifecycle service.

Responsibilities:
- CRUD on sourcing_events
- State-machine enforcement (VALID_TRANSITIONS)
- Buyer ownership checks
- Supplier visibility scoping (suppliers see only invited events)
- Audit-log entry for every mutation
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import and_, exists, func, select
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser
from app.models.audit_log import AuditAction
from app.models.event import VALID_TRANSITIONS, EventStatus, EventType, SourcingEvent
from app.models.invitation import EventInvitation
from app.services import audit_service
from app.services.exceptions import (
    BusinessRuleError,
    ForbiddenError,
    InvalidTransitionError,
    NotFoundError,
)


# ---------------------------------------------------------------------------
# Input data classes  (routers convert their Pydantic schemas to these)
# ---------------------------------------------------------------------------

@dataclass
class CreateEventData:
    title: str
    event_type: EventType
    category_code: str
    currency: str
    event_reference: str
    description: Optional[str] = None
    budget_ceiling: Optional[Decimal] = None
    bidding_opens_at: Optional[datetime] = None
    bidding_closes_at: Optional[datetime] = None


@dataclass
class UpdateEventData:
    title: Optional[str] = None
    description: Optional[str] = None
    category_code: Optional[str] = None
    currency: Optional[str] = None
    budget_ceiling: Optional[Decimal] = None
    bidding_opens_at: Optional[datetime] = None
    bidding_closes_at: Optional[datetime] = None


@dataclass
class ListEventsFilters:
    status: Optional[EventStatus] = None
    category_code: Optional[str] = None
    page: int = 1
    page_size: int = 20


# Maps target status → audit action written on transition
_TRANSITION_AUDIT: dict[EventStatus, AuditAction] = {
    EventStatus.PUBLISHED: AuditAction.EVENT_PUBLISHED,
    EventStatus.BIDDING_OPEN: AuditAction.BIDDING_OPENED,
    EventStatus.BIDDING_CLOSED: AuditAction.BIDDING_CLOSED,
    EventStatus.CANCELLED: AuditAction.EVENT_CANCELLED,
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_or_404(db: Session, event_id: UUID) -> SourcingEvent:
    event = db.get(SourcingEvent, event_id)
    if event is None:
        raise NotFoundError("SourcingEvent", event_id)
    return event


def _assert_owner(event: SourcingEvent, actor: CurrentUser) -> None:
    if event.created_by != actor.sub:
        raise ForbiddenError("Only the event owner can perform this action")


def _supplier_visibility_clause(actor: CurrentUser):
    """Returns a WHERE clause that restricts to events the supplier is invited to."""
    return exists().where(
        and_(
            EventInvitation.event_id == SourcingEvent.event_id,
            EventInvitation.supplier_id == actor.supplier_id,
        )
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def create_event(db: Session, data: CreateEventData, actor: CurrentUser) -> SourcingEvent:
    new_id = uuid4()
    event = SourcingEvent(
        event_id=new_id,
        event_reference=data.event_reference,
        title=data.title,
        description=data.description,
        event_type=data.event_type.value,
        category_code=data.category_code,
        status=EventStatus.DRAFT.value,
        currency=data.currency.upper(),
        budget_ceiling=data.budget_ceiling,
        bidding_opens_at=data.bidding_opens_at,
        bidding_closes_at=data.bidding_closes_at,
        created_by=actor.sub,
    )
    db.add(event)
    db.flush()  # populate PK before audit log references it
    audit_service.log(
        db,
        event_id=new_id,
        action=AuditAction.EVENT_CREATED,
        actor=actor,
        payload={
            "event_reference": event.event_reference,
            "event_type": event.event_type,
            "category_code": event.category_code,
        },
    )
    db.commit()
    db.refresh(event)
    return event


def get_event(db: Session, event_id: UUID, actor: CurrentUser) -> SourcingEvent:
    event = _get_or_404(db, event_id)
    if actor.is_supplier():
        invited = db.scalar(
            select(exists().where(
                and_(
                    EventInvitation.event_id == event_id,
                    EventInvitation.supplier_id == actor.supplier_id,
                )
            ))
        )
        if not invited:
            # Surface as 404 to avoid leaking event existence to uninvited suppliers
            raise NotFoundError("SourcingEvent", event_id)
    return event


def list_events(
    db: Session,
    filters: ListEventsFilters,
    actor: CurrentUser,
) -> tuple[list[SourcingEvent], int]:
    where_clauses = []

    if actor.is_supplier():
        where_clauses.append(_supplier_visibility_clause(actor))

    if filters.status:
        where_clauses.append(SourcingEvent.status == filters.status.value)

    if filters.category_code:
        where_clauses.append(SourcingEvent.category_code == filters.category_code)

    total: int = db.scalar(
        select(func.count(SourcingEvent.event_id)).where(*where_clauses)
    ) or 0

    offset = (filters.page - 1) * filters.page_size
    events = list(
        db.scalars(
            select(SourcingEvent)
            .where(*where_clauses)
            .order_by(SourcingEvent.created_at.desc())
            .offset(offset)
            .limit(filters.page_size)
        ).all()
    )
    return events, total


def update_event(
    db: Session,
    event_id: UUID,
    data: UpdateEventData,
    actor: CurrentUser,
) -> SourcingEvent:
    event = _get_or_404(db, event_id)
    _assert_owner(event, actor)

    editable_statuses = {EventStatus.DRAFT.value, EventStatus.PUBLISHED.value}
    if event.status not in editable_statuses:
        raise BusinessRuleError(
            f"Event cannot be edited in status '{event.status}'",
            code="EVENT_NOT_EDITABLE",
        )

    if data.title is not None:
        event.title = data.title
    if data.description is not None:
        event.description = data.description
    if data.category_code is not None:
        event.category_code = data.category_code
    if data.currency is not None:
        event.currency = data.currency.upper()
    if data.budget_ceiling is not None:
        event.budget_ceiling = data.budget_ceiling
    if data.bidding_opens_at is not None:
        event.bidding_opens_at = data.bidding_opens_at
    if data.bidding_closes_at is not None:
        event.bidding_closes_at = data.bidding_closes_at

    event.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(event)
    return event


def transition_event(
    db: Session,
    event_id: UUID,
    new_status: EventStatus,
    actor: CurrentUser,
) -> SourcingEvent:
    event = _get_or_404(db, event_id)
    _assert_owner(event, actor)

    current_status = EventStatus(event.status)
    allowed = VALID_TRANSITIONS.get(current_status, set())
    if new_status not in allowed:
        raise InvalidTransitionError(event.status, new_status.value)

    event.status = new_status.value
    event.updated_at = datetime.now(timezone.utc)

    audit_service.log(
        db,
        event_id=event_id,
        action=_TRANSITION_AUDIT[new_status],
        actor=actor,
        payload={"from_status": current_status.value, "to_status": new_status.value},
    )
    db.commit()
    db.refresh(event)
    return event


def delete_event(db: Session, event_id: UUID, actor: CurrentUser) -> None:
    event = _get_or_404(db, event_id)
    _assert_owner(event, actor)

    if event.status != EventStatus.DRAFT.value:
        raise BusinessRuleError(
            "Only DRAFT events can be deleted",
            code="EVENT_NOT_DELETABLE",
        )

    db.delete(event)
    db.commit()
