"""Unit tests for bid_service.py.

Key focus areas:
  - Pre-flight checks run in priority order (event status → invitation → duplicate → currency)
  - Eligibility check fires only after all local checks pass (no wasted Service A calls)
  - Soft delete semantics for withdraw
  - Deadline enforcement on update
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.dependencies import CurrentUser
from app.models.bid import Bid
from app.models.event import EventStatus, SourcingEvent
from app.models.invitation import EventInvitation, InvitationStatus
from app.services.bid_service import (
    SubmitBidData,
    UpdateBidData,
    submit_bid,
    update_bid,
    withdraw_bid,
)
from app.services.eligibility_client import EligibilityResponse, EligibilityUnavailableError
from app.services.exceptions import BusinessRuleError, ConflictError, ForbiddenError


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

SUPPLIER_UUID = uuid4()
SUPPLIER_STR = str(SUPPLIER_UUID)


def _db():
    return MagicMock()


def _event(
    status: str = "BIDDING_OPEN",
    currency: str = "USD",
    closes_at: datetime | None = None,
) -> SourcingEvent:
    return SourcingEvent(
        event_id=uuid4(),
        event_reference="RFQ-001",
        title="Test",
        event_type="RFQ",
        category_code="IT",
        status=status,
        currency=currency,
        created_by="buyer-001",
        bidding_closes_at=closes_at,
    )


def _invitation(status: str = "ACCEPTED", supplier_id=None) -> EventInvitation:
    return EventInvitation(
        invitation_id=uuid4(),
        event_id=uuid4(),
        supplier_id=supplier_id or SUPPLIER_UUID,
        eligibility_snapshot="{}",
        invitation_status=status,
        invited_at=datetime.now(timezone.utc),
        invited_by="buyer-001",
    )


def _bid(is_withdrawn: bool = False, supplier_id=None) -> Bid:
    s_id = supplier_id or SUPPLIER_UUID
    return Bid(
        bid_id=uuid4(),
        event_id=uuid4(),
        supplier_id=s_id,
        invitation_id=uuid4(),
        bid_amount=Decimal("1000.00"),
        currency="USD",
        is_withdrawn=is_withdrawn,
        eligibility_snapshot="{}",
        submitted_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )


def _eligibility() -> EligibilityResponse:
    return EligibilityResponse(
        supplier_id=SUPPLIER_UUID,
        is_eligible=True,
        status="APPROVED",
        blocking_reasons=[],
        categories=[],
        checked_at=datetime.now(timezone.utc),
    )


def _supplier_actor(supplier_id: str | None = None) -> CurrentUser:
    return CurrentUser(
        sub="supplier-001",
        roles=["supplier"],
        supplier_id=supplier_id or SUPPLIER_STR,
    )


def _submit_data(**kwargs) -> SubmitBidData:
    defaults = dict(bid_amount=Decimal("5000.00"), currency="USD")
    defaults.update(kwargs)
    return SubmitBidData(**defaults)


# ---------------------------------------------------------------------------
# submit_bid — pre-flight ordering
# ---------------------------------------------------------------------------

class TestSubmitBid:
    @patch("app.services.bid_service.check_eligibility")
    def test_success_inserts_bid_with_snapshot(self, mock_check):
        mock_check.return_value = _eligibility()
        inv = _invitation(supplier_id=SUPPLIER_UUID)

        db = _db()
        db.get.return_value = _event()
        db.scalar.side_effect = [inv, None]  # invitation found, no duplicate

        submit_bid(db, uuid4(), _submit_data(), _supplier_actor(), "token")

        added_bid: Bid = db.add.call_args_list[0][0][0]
        assert added_bid.is_withdrawn is False
        assert len(added_bid.eligibility_snapshot) > 2  # snapshot populated
        mock_check.assert_called_once()

    @patch("app.services.bid_service.check_eligibility")
    def test_event_not_bidding_open_blocks_before_eligibility(self, mock_check):
        db = _db()
        db.get.return_value = _event(status="PUBLISHED")

        with pytest.raises(BusinessRuleError) as exc_info:
            submit_bid(db, uuid4(), _submit_data(), _supplier_actor(), "token")

        assert exc_info.value.code == "EVENT_NOT_OPEN_FOR_BIDDING"
        mock_check.assert_not_called()

    @patch("app.services.bid_service.check_eligibility")
    def test_no_accepted_invitation_blocks_before_eligibility(self, mock_check):
        db = _db()
        db.get.return_value = _event()
        db.scalar.return_value = None  # no accepted invitation

        with pytest.raises(BusinessRuleError) as exc_info:
            submit_bid(db, uuid4(), _submit_data(), _supplier_actor(), "token")

        assert exc_info.value.code == "INVITATION_NOT_ACCEPTED"
        mock_check.assert_not_called()

    @patch("app.services.bid_service.check_eligibility")
    def test_duplicate_active_bid_blocks_before_eligibility(self, mock_check):
        inv = _invitation(supplier_id=SUPPLIER_UUID)
        existing = _bid(supplier_id=SUPPLIER_UUID)

        db = _db()
        db.get.return_value = _event()
        db.scalar.side_effect = [inv, existing]

        with pytest.raises(ConflictError) as exc_info:
            submit_bid(db, uuid4(), _submit_data(), _supplier_actor(), "token")

        assert exc_info.value.code == "BID_ALREADY_EXISTS"
        mock_check.assert_not_called()

    @patch("app.services.bid_service.check_eligibility")
    def test_currency_mismatch_blocks_before_eligibility(self, mock_check):
        inv = _invitation(supplier_id=SUPPLIER_UUID)

        db = _db()
        db.get.return_value = _event(currency="EUR")
        db.scalar.side_effect = [inv, None]

        with pytest.raises(BusinessRuleError) as exc_info:
            submit_bid(db, uuid4(), _submit_data(currency="USD"), _supplier_actor(), "token")

        assert exc_info.value.code == "CURRENCY_MISMATCH"
        mock_check.assert_not_called()

    @patch("app.services.bid_service.check_eligibility")
    def test_eligibility_unavailable_propagates(self, mock_check):
        inv = _invitation(supplier_id=SUPPLIER_UUID)
        mock_check.side_effect = EligibilityUnavailableError("timeout")

        db = _db()
        db.get.return_value = _event()
        db.scalar.side_effect = [inv, None]

        with pytest.raises(EligibilityUnavailableError):
            submit_bid(db, uuid4(), _submit_data(), _supplier_actor(), "token")

        db.add.assert_not_called()


# ---------------------------------------------------------------------------
# update_bid
# ---------------------------------------------------------------------------

class TestUpdateBid:
    def test_successful_update_changes_amount(self):
        bid = _bid()
        db = _db()
        db.get.side_effect = lambda model, pk: {Bid: bid, SourcingEvent: _event()}.get(model)

        update_bid(db, bid.bid_id, UpdateBidData(bid_amount=Decimal("9999.99")), _supplier_actor())

        assert bid.bid_amount == Decimal("9999.99")
        db.commit.assert_called_once()

    def test_update_past_deadline_raises(self):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        event = _event(closes_at=past)
        bid = _bid()
        db = _db()
        db.get.side_effect = lambda model, pk: {Bid: bid, SourcingEvent: event}.get(model)

        with pytest.raises(BusinessRuleError) as exc_info:
            update_bid(db, bid.bid_id, UpdateBidData(bid_amount=Decimal("1")), _supplier_actor())

        assert exc_info.value.code == "BIDDING_DEADLINE_PASSED"

    def test_update_withdrawn_bid_raises(self):
        bid = _bid(is_withdrawn=True)
        db = _db()
        db.get.return_value = bid

        with pytest.raises(BusinessRuleError) as exc_info:
            update_bid(db, bid.bid_id, UpdateBidData(bid_amount=Decimal("1")), _supplier_actor())

        assert exc_info.value.code == "BID_WITHDRAWN"

    def test_another_suppliers_bid_raises_forbidden(self):
        bid = _bid(supplier_id=uuid4())  # different supplier
        db = _db()
        db.get.return_value = bid

        other_actor = _supplier_actor(supplier_id=str(uuid4()))

        with pytest.raises(ForbiddenError):
            update_bid(db, bid.bid_id, UpdateBidData(bid_amount=Decimal("1")), other_actor)


# ---------------------------------------------------------------------------
# withdraw_bid
# ---------------------------------------------------------------------------

class TestWithdrawBid:
    def test_withdraw_sets_is_withdrawn_true(self):
        bid = _bid()
        db = _db()
        db.get.return_value = bid

        withdraw_bid(db, bid.bid_id, _supplier_actor())

        assert bid.is_withdrawn is True
        db.commit.assert_called_once()

    def test_withdraw_writes_audit_entry(self):
        bid = _bid()
        db = _db()
        db.get.return_value = bid

        withdraw_bid(db, bid.bid_id, _supplier_actor())

        db.add.assert_called_once()  # audit log

    def test_double_withdraw_raises(self):
        bid = _bid(is_withdrawn=True)
        db = _db()
        db.get.return_value = bid

        with pytest.raises(BusinessRuleError) as exc_info:
            withdraw_bid(db, bid.bid_id, _supplier_actor())

        assert exc_info.value.code == "BID_ALREADY_WITHDRAWN"

    def test_another_suppliers_bid_cannot_be_withdrawn(self):
        bid = _bid(supplier_id=uuid4())
        db = _db()
        db.get.return_value = bid

        with pytest.raises(ForbiddenError):
            withdraw_bid(db, bid.bid_id, _supplier_actor(supplier_id=str(uuid4())))
