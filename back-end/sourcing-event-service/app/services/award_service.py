"""Award service.

Records the award decision on an event that has reached BIDDING_CLOSED.
Validates that the winning supplier has an active (non-withdrawn) bid before
transitioning the event to AWARDED.
"""

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser
from app.models.audit_log import AuditAction
from app.models.bid import Bid
from app.models.event import EventStatus, SourcingEvent
from app.services import audit_service
from app.services.exceptions import BusinessRuleError, ForbiddenError, NotFoundError


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_event_or_404(db: Session, event_id: UUID) -> SourcingEvent:
    event = db.get(SourcingEvent, event_id)
    if event is None:
        raise NotFoundError("SourcingEvent", event_id)
    return event


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def award_event(
    db: Session,
    event_id: UUID,
    supplier_id: UUID,
    actor: CurrentUser,
) -> SourcingEvent:
    """Award the event to the specified supplier.

    Gates:
      1. Actor must be the event owner.
      2. Event must be in BIDDING_CLOSED status.
      3. The winning supplier must have an active bid.
    """
    event = _get_event_or_404(db, event_id)

    if event.created_by != actor.sub:
        raise ForbiddenError("Only the event owner can record an award decision")

    if event.status != EventStatus.BIDDING_CLOSED.value:
        raise BusinessRuleError(
            f"Awards can only be recorded when the event is BIDDING_CLOSED "
            f"(current status: '{event.status}')",
            code="EVENT_NOT_BIDDING_CLOSED",
        )

    winning_bid = db.scalar(
        select(Bid).where(
            and_(
                Bid.event_id == event_id,
                Bid.supplier_id == supplier_id,
                Bid.is_withdrawn == False,  # noqa: E712
            )
        )
    )
    if winning_bid is None:
        raise BusinessRuleError(
            f"Supplier {supplier_id} does not have an active bid for this event",
            code="NO_ACTIVE_BID_FROM_SUPPLIER",
        )

    now = datetime.now(timezone.utc)
    event.awarded_to_supplier_id = supplier_id
    event.awarded_at = now
    event.status = EventStatus.AWARDED.value
    event.updated_at = now

    audit_service.log(
        db,
        event_id=event_id,
        action=AuditAction.EVENT_AWARDED,
        actor=actor,
        payload={
            "awarded_to_supplier_id": str(supplier_id),
            "winning_bid_id": str(winning_bid.bid_id),
            "winning_bid_amount": str(winning_bid.bid_amount),
        },
    )
    db.commit()
    db.refresh(event)
    return event


def get_award(
    db: Session,
    event_id: UUID,
    actor: CurrentUser,
) -> SourcingEvent:
    """Return the event record if it has been awarded."""
    event = _get_event_or_404(db, event_id)

    if event.status != EventStatus.AWARDED.value:
        raise NotFoundError("Award", event_id)

    return event
