"""Supplier invitation service.

Invitation lifecycle:
  SENT → ACCEPTED | DECLINED   (supplier responds)
  SENT | ACCEPTED → WITHDRAWN   (buyer withdraws)

Eligibility is checked at invitation time and the full Service A response is
stored as an immutable JSON snapshot on the invitation record.
"""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.dependencies import CurrentUser
from app.models.audit_log import AuditAction
from app.models.event import EventStatus, SourcingEvent
from app.models.invitation import EventInvitation, InvitationStatus
from app.services import audit_service
from app.services.eligibility_client import (
    EligibilityUnavailableError,
    SupplierIneligibleError,
    SupplierNotFoundError,
    check_eligibility,
)
from app.services.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _get_event_or_404(db: Session, event_id: UUID) -> SourcingEvent:
    event = db.get(SourcingEvent, event_id)
    if event is None:
        raise NotFoundError("SourcingEvent", event_id)
    return event


def _get_invitation_or_404(db: Session, invitation_id: UUID) -> EventInvitation:
    inv = db.get(EventInvitation, invitation_id)
    if inv is None:
        raise NotFoundError("EventInvitation", invitation_id)
    return inv


def _assert_buyer_owns_event(db: Session, event_id: UUID, actor: CurrentUser) -> SourcingEvent:
    event = _get_event_or_404(db, event_id)
    if event.created_by != actor.sub:
        raise ForbiddenError("Only the event owner can manage invitations")
    return event


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def invite_supplier(
    db: Session,
    event_id: UUID,
    supplier_id: UUID,
    actor: CurrentUser,
    bearer_token: str,
) -> EventInvitation:
    """Invite a supplier to an event.

    Gates:
      1. Event must be PUBLISHED or BIDDING_OPEN.
      2. No existing invitation for this (event, supplier) pair.
      3. Real-time eligibility check against Service A — hard block on failure.
    """
    event = _assert_buyer_owns_event(db, event_id, actor)

    invitable_statuses = {EventStatus.PUBLISHED.value, EventStatus.BIDDING_OPEN.value}
    if event.status not in invitable_statuses:
        raise BusinessRuleError(
            f"Cannot invite suppliers to an event in status '{event.status}'",
            code="INVALID_EVENT_STATUS_FOR_INVITATION",
        )

    existing = db.scalar(
        select(EventInvitation).where(
            and_(
                EventInvitation.event_id == event_id,
                EventInvitation.supplier_id == supplier_id,
            )
        )
    )
    if existing is not None:
        raise ConflictError(
            f"Supplier {supplier_id} has already been invited to this event",
            code="INVITATION_ALREADY_EXISTS",
        )

    # Hard gate — propagate domain exceptions to the router unchanged
    eligibility = check_eligibility(supplier_id, bearer_token)

    new_id = uuid4()
    invitation = EventInvitation(
        invitation_id=new_id,
        event_id=event_id,
        supplier_id=supplier_id,
        eligibility_snapshot=eligibility.model_dump_json(),
        invitation_status=InvitationStatus.SENT.value,
        invited_at=datetime.now(timezone.utc),
        invited_by=actor.sub,
    )
    db.add(invitation)
    db.flush()
    audit_service.log(
        db,
        event_id=event_id,
        action=AuditAction.SUPPLIER_INVITED,
        actor=actor,
        payload={
            "invitation_id": str(new_id),
            "supplier_id": str(supplier_id),
            "eligibility_status": eligibility.status,
        },
    )
    db.commit()
    db.refresh(invitation)
    return invitation


def list_invitations(
    db: Session,
    event_id: UUID,
    actor: CurrentUser,
) -> list[EventInvitation]:
    """Return all invitations for an event.

    Buyers and admins see every invitation.
    Suppliers see only their own (scoped by supplier_id claim).
    """
    stmt = select(EventInvitation).where(EventInvitation.event_id == event_id)

    if actor.is_supplier():
        stmt = stmt.where(EventInvitation.supplier_id == actor.supplier_id)

    return list(db.scalars(stmt).all())


def get_invitation(
    db: Session,
    invitation_id: UUID,
    actor: CurrentUser,
) -> EventInvitation:
    inv = _get_invitation_or_404(db, invitation_id)

    if actor.is_supplier() and str(inv.supplier_id) != actor.supplier_id:
        raise NotFoundError("EventInvitation", invitation_id)

    return inv


def respond_to_invitation(
    db: Session,
    invitation_id: UUID,
    new_status: InvitationStatus,
    actor: CurrentUser,
) -> EventInvitation:
    """Supplier accepts or declines an invitation.

    Only SENT invitations can be responded to.
    """
    if new_status not in (InvitationStatus.ACCEPTED, InvitationStatus.DECLINED):
        raise BusinessRuleError(
            "Suppliers can only accept or decline an invitation",
            code="INVALID_INVITATION_RESPONSE",
        )

    inv = _get_invitation_or_404(db, invitation_id)

    if str(inv.supplier_id) != actor.supplier_id:
        raise ForbiddenError("You can only respond to your own invitations")

    if inv.invitation_status != InvitationStatus.SENT.value:
        raise BusinessRuleError(
            f"Cannot respond to an invitation in status '{inv.invitation_status}'",
            code="INVITATION_NOT_RESPONDABLE",
        )

    inv.invitation_status = new_status.value
    inv.responded_at = datetime.now(timezone.utc)

    audit_action = (
        AuditAction.INVITATION_ACCEPTED
        if new_status == InvitationStatus.ACCEPTED
        else AuditAction.INVITATION_DECLINED
    )
    audit_service.log(
        db,
        event_id=inv.event_id,
        action=audit_action,
        actor=actor,
        payload={
            "invitation_id": str(invitation_id),
            "supplier_id": str(inv.supplier_id),
        },
    )
    db.commit()
    db.refresh(inv)
    return inv


def withdraw_invitation(
    db: Session,
    invitation_id: UUID,
    actor: CurrentUser,
) -> EventInvitation:
    """Buyer withdraws an invitation (SENT or ACCEPTED → WITHDRAWN)."""
    inv = _get_invitation_or_404(db, invitation_id)

    event = _get_event_or_404(db, inv.event_id)
    if event.created_by != actor.sub:
        raise ForbiddenError("Only the event owner can withdraw invitations")

    withdrawable = {InvitationStatus.SENT.value, InvitationStatus.ACCEPTED.value}
    if inv.invitation_status not in withdrawable:
        raise BusinessRuleError(
            f"Cannot withdraw an invitation in status '{inv.invitation_status}'",
            code="INVITATION_NOT_WITHDRAWABLE",
        )

    inv.invitation_status = InvitationStatus.WITHDRAWN.value
    inv.responded_at = datetime.now(timezone.utc)

    audit_service.log(
        db,
        event_id=inv.event_id,
        action=AuditAction.INVITATION_WITHDRAWN,
        actor=actor,
        payload={
            "invitation_id": str(invitation_id),
            "supplier_id": str(inv.supplier_id),
        },
    )
    db.commit()
    db.refresh(inv)
    return inv
