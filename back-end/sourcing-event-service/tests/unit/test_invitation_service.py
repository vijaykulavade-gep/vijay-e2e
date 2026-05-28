"""Unit tests for invitation_service.py.

Key scenarios:
  - Eligibility gate blocks ineligible / not-found / unavailable suppliers
  - Duplicate invitation detection fires before eligibility check (no wasted calls)
  - Supplier scoping on respond/withdraw
  - Status-machine transitions for invitations
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.dependencies import CurrentUser
from app.models.event import EventStatus, SourcingEvent
from app.models.invitation import EventInvitation, InvitationStatus
from app.services.eligibility_client import (
    EligibilityResponse,
    EligibilityUnavailableError,
    SupplierIneligibleError,
    SupplierNotFoundError,
)
from app.services.exceptions import BusinessRuleError, ConflictError, ForbiddenError
from app.services.invitation_service import (
    invite_supplier,
    respond_to_invitation,
    withdraw_invitation,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _db():
    db = MagicMock()
    return db


def _event(status: str = "PUBLISHED", created_by: str = "buyer-001") -> SourcingEvent:
    return SourcingEvent(
        event_id=uuid4(),
        event_reference="RFQ-001",
        title="Test",
        event_type="RFQ",
        category_code="IT",
        status=status,
        currency="USD",
        created_by=created_by,
    )


def _invitation(status: str = "SENT", supplier_id=None) -> EventInvitation:
    s_id = supplier_id or uuid4()
    return EventInvitation(
        invitation_id=uuid4(),
        event_id=uuid4(),
        supplier_id=s_id,
        eligibility_snapshot="{}",
        invitation_status=status,
        invited_at=datetime.now(timezone.utc),
        invited_by="buyer-001",
    )


def _eligibility(supplier_id) -> EligibilityResponse:
    return EligibilityResponse(
        supplier_id=supplier_id,
        is_eligible=True,
        status="APPROVED",
        blocking_reasons=[],
        categories=["IT"],
        checked_at=datetime.now(timezone.utc),
    )


def _buyer() -> CurrentUser:
    return CurrentUser(sub="buyer-001", roles=["buyer"])


def _supplier(supplier_id: str = "sup-001") -> CurrentUser:
    return CurrentUser(sub="supplier-001", roles=["supplier"], supplier_id=supplier_id)


# ---------------------------------------------------------------------------
# invite_supplier
# ---------------------------------------------------------------------------

class TestInviteSupplier:
    @patch("app.services.invitation_service.check_eligibility")
    def test_success_creates_invitation_with_snapshot(self, mock_check):
        supplier_id = uuid4()
        mock_check.return_value = _eligibility(supplier_id)

        db = _db()
        db.get.return_value = _event(status="PUBLISHED")
        db.scalar.return_value = None  # no existing invitation

        invite_supplier(db, uuid4(), supplier_id, _buyer(), "token")

        added_inv: EventInvitation = db.add.call_args_list[0][0][0]
        assert added_inv.invitation_status == InvitationStatus.SENT.value
        assert added_inv.invited_by == "buyer-001"
        assert len(added_inv.eligibility_snapshot) > 2  # non-empty JSON

    @patch("app.services.invitation_service.check_eligibility")
    def test_bidding_open_event_also_accepts_invitations(self, mock_check):
        supplier_id = uuid4()
        mock_check.return_value = _eligibility(supplier_id)

        db = _db()
        db.get.return_value = _event(status="BIDDING_OPEN")
        db.scalar.return_value = None

        invite_supplier(db, uuid4(), supplier_id, _buyer(), "token")

        db.commit.assert_called_once()

    @patch("app.services.invitation_service.check_eligibility")
    def test_draft_event_cannot_have_invitations(self, mock_check):
        db = _db()
        db.get.return_value = _event(status="DRAFT")

        with pytest.raises(BusinessRuleError) as exc_info:
            invite_supplier(db, uuid4(), uuid4(), _buyer(), "token")

        assert exc_info.value.code == "INVALID_EVENT_STATUS_FOR_INVITATION"
        mock_check.assert_not_called()

    @patch("app.services.invitation_service.check_eligibility")
    def test_duplicate_invitation_raises_before_eligibility_check(self, mock_check):
        db = _db()
        db.get.return_value = _event(status="PUBLISHED")
        db.scalar.return_value = _invitation()  # existing record

        with pytest.raises(ConflictError) as exc_info:
            invite_supplier(db, uuid4(), uuid4(), _buyer(), "token")

        assert exc_info.value.code == "INVITATION_ALREADY_EXISTS"
        mock_check.assert_not_called()

    @patch("app.services.invitation_service.check_eligibility")
    def test_ineligible_supplier_invitation_not_persisted(self, mock_check):
        supplier_id = uuid4()
        mock_check.side_effect = SupplierIneligibleError(
            supplier_id, ["SUSPENDED", "EXPIRED_COMPLIANCE_DOCUMENT"]
        )

        db = _db()
        db.get.return_value = _event(status="PUBLISHED")
        db.scalar.return_value = None

        with pytest.raises(SupplierIneligibleError):
            invite_supplier(db, uuid4(), supplier_id, _buyer(), "token")

        db.add.assert_not_called()
        db.commit.assert_not_called()

    @patch("app.services.invitation_service.check_eligibility")
    def test_supplier_not_found_propagates(self, mock_check):
        supplier_id = uuid4()
        mock_check.side_effect = SupplierNotFoundError(supplier_id)

        db = _db()
        db.get.return_value = _event(status="PUBLISHED")
        db.scalar.return_value = None

        with pytest.raises(SupplierNotFoundError):
            invite_supplier(db, uuid4(), supplier_id, _buyer(), "token")

    @patch("app.services.invitation_service.check_eligibility")
    def test_eligibility_unavailable_propagates(self, mock_check):
        mock_check.side_effect = EligibilityUnavailableError("timeout")

        db = _db()
        db.get.return_value = _event(status="PUBLISHED")
        db.scalar.return_value = None

        with pytest.raises(EligibilityUnavailableError):
            invite_supplier(db, uuid4(), uuid4(), _buyer(), "token")


# ---------------------------------------------------------------------------
# respond_to_invitation
# ---------------------------------------------------------------------------

class TestRespondToInvitation:
    def test_supplier_can_accept_sent_invitation(self):
        supplier_id = uuid4()
        inv = _invitation(status="SENT", supplier_id=supplier_id)
        db = _db()
        db.get.return_value = inv
        actor = _supplier(supplier_id=str(supplier_id))

        respond_to_invitation(db, inv.invitation_id, InvitationStatus.ACCEPTED, actor)

        assert inv.invitation_status == InvitationStatus.ACCEPTED.value
        assert inv.responded_at is not None
        db.commit.assert_called_once()

    def test_supplier_can_decline_sent_invitation(self):
        supplier_id = uuid4()
        inv = _invitation(status="SENT", supplier_id=supplier_id)
        db = _db()
        db.get.return_value = inv

        respond_to_invitation(
            db,
            inv.invitation_id,
            InvitationStatus.DECLINED,
            _supplier(supplier_id=str(supplier_id)),
        )

        assert inv.invitation_status == InvitationStatus.DECLINED.value

    def test_supplier_cannot_respond_to_another_suppliers_invitation(self):
        inv = _invitation(status="SENT", supplier_id=uuid4())
        db = _db()
        db.get.return_value = inv
        actor = _supplier(supplier_id="completely-different-supplier")

        with pytest.raises(ForbiddenError):
            respond_to_invitation(db, inv.invitation_id, InvitationStatus.ACCEPTED, actor)

    def test_already_accepted_invitation_cannot_be_re_responded(self):
        supplier_id = uuid4()
        inv = _invitation(status="ACCEPTED", supplier_id=supplier_id)
        db = _db()
        db.get.return_value = inv

        with pytest.raises(BusinessRuleError) as exc_info:
            respond_to_invitation(
                db,
                inv.invitation_id,
                InvitationStatus.ACCEPTED,
                _supplier(supplier_id=str(supplier_id)),
            )

        assert exc_info.value.code == "INVITATION_NOT_RESPONDABLE"

    def test_withdrawn_invitation_cannot_be_responded_to(self):
        supplier_id = uuid4()
        inv = _invitation(status="WITHDRAWN", supplier_id=supplier_id)
        db = _db()
        db.get.return_value = inv

        with pytest.raises(BusinessRuleError):
            respond_to_invitation(
                db,
                inv.invitation_id,
                InvitationStatus.ACCEPTED,
                _supplier(supplier_id=str(supplier_id)),
            )


# ---------------------------------------------------------------------------
# withdraw_invitation
# ---------------------------------------------------------------------------

class TestWithdrawInvitation:
    def test_buyer_can_withdraw_sent_invitation(self):
        inv = _invitation(status="SENT")
        event = _event(created_by="buyer-001")
        inv.event_id = event.event_id

        db = _db()
        db.get.side_effect = lambda model, pk: {
            type(inv): inv,
            SourcingEvent: event,
        }.get(model)

        withdraw_invitation(db, inv.invitation_id, _buyer())

        assert inv.invitation_status == InvitationStatus.WITHDRAWN.value
        db.commit.assert_called_once()

    def test_buyer_can_withdraw_accepted_invitation(self):
        inv = _invitation(status="ACCEPTED")
        event = _event(created_by="buyer-001")
        inv.event_id = event.event_id

        db = _db()
        db.get.side_effect = lambda model, pk: {
            type(inv): inv,
            SourcingEvent: event,
        }.get(model)

        withdraw_invitation(db, inv.invitation_id, _buyer())

        assert inv.invitation_status == InvitationStatus.WITHDRAWN.value

    def test_declined_invitation_cannot_be_withdrawn(self):
        inv = _invitation(status="DECLINED")
        event = _event(created_by="buyer-001")
        inv.event_id = event.event_id

        db = _db()
        db.get.side_effect = lambda model, pk: {
            type(inv): inv,
            SourcingEvent: event,
        }.get(model)

        with pytest.raises(BusinessRuleError) as exc_info:
            withdraw_invitation(db, inv.invitation_id, _buyer())

        assert exc_info.value.code == "INVITATION_NOT_WITHDRAWABLE"

    def test_non_owner_cannot_withdraw(self):
        inv = _invitation(status="SENT")
        event = _event(created_by="real-owner")
        inv.event_id = event.event_id

        db = _db()
        db.get.side_effect = lambda model, pk: {
            type(inv): inv,
            SourcingEvent: event,
        }.get(model)

        with pytest.raises(ForbiddenError):
            withdraw_invitation(db, inv.invitation_id, _buyer())  # buyer-001 != real-owner
