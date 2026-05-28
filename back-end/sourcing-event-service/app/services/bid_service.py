"""Bid submission service.

Eligibility is re-checked in real time at submission (the invitation-time snapshot
is intentionally NOT reused — the spec requires a fresh check per bid).

Key constraints enforced:
  - Event must be BIDDING_OPEN.
  - Supplier must have an ACCEPTED invitation.
  - Only one active (non-withdrawn) bid per supplier per event.
  - Bid currency must match event currency.
  - Updates are only allowed before bidding_closes_at.
  - Withdrawals soft-delete (is_withdrawn = True) and remain in the audit trail.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Optional
from uuid import UUID, uuid4

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser
from app.models.audit_log import AuditAction
from app.models.bid import Bid
from app.models.event import EventStatus, SourcingEvent
from app.models.invitation import EventInvitation, InvitationStatus
from app.services import audit_service
from app.services.eligibility_client import check_eligibility
from app.services.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)


# ---------------------------------------------------------------------------
# Input data classes
# ---------------------------------------------------------------------------

@dataclass
class SubmitBidData:
    bid_amount: Decimal
    currency: str
    technical_proposal_url: Optional[str] = None
    notes: Optional[str] = None


@dataclass
class UpdateBidData:
    bid_amount: Optional[Decimal] = None
    technical_proposal_url: Optional[str] = None
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_event_or_404(db: Session, event_id: UUID) -> SourcingEvent:
    event = db.get(SourcingEvent, event_id)
    if event is None:
        raise NotFoundError("SourcingEvent", event_id)
    return event


def _get_bid_or_404(db: Session, bid_id: UUID) -> Bid:
    bid = db.get(Bid, bid_id)
    if bid is None:
        raise NotFoundError("Bid", bid_id)
    return bid


def _assert_bid_owner(bid: Bid, actor: CurrentUser) -> None:
    if str(bid.supplier_id) != actor.supplier_id:
        raise ForbiddenError("You can only manage your own bids")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def submit_bid(
    db: Session,
    event_id: UUID,
    data: SubmitBidData,
    actor: CurrentUser,
    bearer_token: str,
) -> Bid:
    """Submit a bid.

    Order of checks (to minimise unnecessary Service A calls):
      1. Event is BIDDING_OPEN
      2. Supplier has an ACCEPTED invitation
      3. No existing active bid
      4. Currency matches
      5. Real-time eligibility check  ← calls Service A
      6. Insert bid + audit
    """
    event = _get_event_or_404(db, event_id)

    if event.status != EventStatus.BIDDING_OPEN.value:
        raise BusinessRuleError(
            f"Bids can only be submitted when the event is BIDDING_OPEN "
            f"(current status: '{event.status}')",
            code="EVENT_NOT_OPEN_FOR_BIDDING",
        )

    invitation = db.scalar(
        select(EventInvitation).where(
            and_(
                EventInvitation.event_id == event_id,
                EventInvitation.supplier_id == actor.supplier_id,
                EventInvitation.invitation_status == InvitationStatus.ACCEPTED.value,
            )
        )
    )
    if invitation is None:
        raise BusinessRuleError(
            "You must have an accepted invitation to submit a bid",
            code="INVITATION_NOT_ACCEPTED",
        )

    existing_bid = db.scalar(
        select(Bid).where(
            and_(
                Bid.event_id == event_id,
                Bid.supplier_id == actor.supplier_id,
                Bid.is_withdrawn == False,  # noqa: E712
            )
        )
    )
    if existing_bid is not None:
        raise ConflictError(
            "You already have an active bid for this event",
            code="BID_ALREADY_EXISTS",
        )

    if data.currency.strip().upper() != event.currency.strip().upper():
        raise BusinessRuleError(
            f"Bid currency '{data.currency}' must match event currency '{event.currency.strip()}'",
            code="CURRENCY_MISMATCH",
        )

    # Hard gate — fresh eligibility check, never cached from invitation
    supplier_id = UUID(actor.supplier_id)  # type: ignore[arg-type]
    eligibility = check_eligibility(supplier_id, bearer_token)

    now = datetime.now(timezone.utc)
    new_id = uuid4()
    bid = Bid(
        bid_id=new_id,
        event_id=event_id,
        supplier_id=supplier_id,
        invitation_id=invitation.invitation_id,
        bid_amount=data.bid_amount,
        currency=data.currency.strip().upper(),
        technical_proposal_url=data.technical_proposal_url,
        notes=data.notes,
        is_withdrawn=False,
        eligibility_snapshot=eligibility.model_dump_json(),
        submitted_at=now,
        updated_at=now,
    )
    db.add(bid)
    db.flush()
    audit_service.log(
        db,
        event_id=event_id,
        action=AuditAction.BID_SUBMITTED,
        actor=actor,
        payload={
            "bid_id": str(new_id),
            "bid_amount": str(data.bid_amount),
            "currency": data.currency.strip().upper(),
        },
    )
    db.commit()
    db.refresh(bid)
    return bid


def list_bids(
    db: Session,
    event_id: UUID,
    actor: CurrentUser,
) -> list[Bid]:
    """Buyers and admins see all non-withdrawn bids.
    Suppliers see only their own non-withdrawn bid."""
    stmt = select(Bid).where(
        and_(
            Bid.event_id == event_id,
            Bid.is_withdrawn == False,  # noqa: E712
        )
    )
    if actor.is_supplier():
        stmt = stmt.where(Bid.supplier_id == actor.supplier_id)

    return list(db.scalars(stmt).all())


def get_bid(
    db: Session,
    bid_id: UUID,
    actor: CurrentUser,
) -> Bid:
    bid = _get_bid_or_404(db, bid_id)

    if actor.is_supplier() and str(bid.supplier_id) != actor.supplier_id:
        raise NotFoundError("Bid", bid_id)

    return bid


def update_bid(
    db: Session,
    bid_id: UUID,
    data: UpdateBidData,
    actor: CurrentUser,
) -> Bid:
    """Update an active bid before the bidding deadline."""
    bid = _get_bid_or_404(db, bid_id)
    _assert_bid_owner(bid, actor)

    if bid.is_withdrawn:
        raise BusinessRuleError("Cannot update a withdrawn bid", code="BID_WITHDRAWN")

    event = _get_event_or_404(db, bid.event_id)

    if event.status != EventStatus.BIDDING_OPEN.value:
        raise BusinessRuleError(
            "Bids can only be updated while the event is BIDDING_OPEN",
            code="EVENT_NOT_OPEN_FOR_BIDDING",
        )

    if event.bidding_closes_at and datetime.now(timezone.utc) > event.bidding_closes_at:
        raise BusinessRuleError(
            "The bidding deadline has passed",
            code="BIDDING_DEADLINE_PASSED",
        )

    if data.bid_amount is not None:
        bid.bid_amount = data.bid_amount
    if data.technical_proposal_url is not None:
        bid.technical_proposal_url = data.technical_proposal_url
    if data.notes is not None:
        bid.notes = data.notes

    bid.updated_at = datetime.now(timezone.utc)

    audit_service.log(
        db,
        event_id=bid.event_id,
        action=AuditAction.BID_UPDATED,
        actor=actor,
        payload={
            "bid_id": str(bid_id),
            "bid_amount": str(bid.bid_amount),
        },
    )
    db.commit()
    db.refresh(bid)
    return bid


def withdraw_bid(
    db: Session,
    bid_id: UUID,
    actor: CurrentUser,
) -> Bid:
    """Soft-delete a bid.  The record is kept for the audit trail."""
    bid = _get_bid_or_404(db, bid_id)
    _assert_bid_owner(bid, actor)

    if bid.is_withdrawn:
        raise BusinessRuleError("Bid has already been withdrawn", code="BID_ALREADY_WITHDRAWN")

    bid.is_withdrawn = True
    bid.updated_at = datetime.now(timezone.utc)

    audit_service.log(
        db,
        event_id=bid.event_id,
        action=AuditAction.BID_WITHDRAWN,
        actor=actor,
        payload={"bid_id": str(bid_id)},
    )
    db.commit()
    db.refresh(bid)
    return bid
