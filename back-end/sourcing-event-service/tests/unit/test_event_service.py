"""Unit tests for event_service.py.

Focuses on the state machine, ownership enforcement, supplier visibility
scoping, and audit-log side effects.  All DB access is via a MagicMock
Session; no real database connection is required.
"""

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock, call
from uuid import uuid4

import pytest

from app.dependencies import CurrentUser
from app.models.event import EventStatus, EventType, SourcingEvent
from app.services.event_service import (
    CreateEventData,
    ListEventsFilters,
    UpdateEventData,
    create_event,
    delete_event,
    get_event,
    list_events,
    transition_event,
    update_event,
)
from app.services.exceptions import (
    BusinessRuleError,
    ForbiddenError,
    InvalidTransitionError,
    NotFoundError,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _db() -> MagicMock:
    db = MagicMock()
    db.get.return_value = None
    db.scalar.return_value = None
    db.scalars.return_value.all.return_value = []
    return db


def _event(
    status: str = "DRAFT",
    created_by: str = "buyer-001",
    currency: str = "USD",
) -> SourcingEvent:
    return SourcingEvent(
        event_id=uuid4(),
        event_reference="RFQ-2026-001",
        title="Test Event",
        event_type=EventType.RFQ.value,
        category_code="IT_HARDWARE",
        status=status,
        currency=currency,
        created_by=created_by,
    )


def _buyer(sub: str = "buyer-001") -> CurrentUser:
    return CurrentUser(sub=sub, roles=["buyer"])


def _supplier(supplier_id: str = "sup-uuid") -> CurrentUser:
    return CurrentUser(sub="supplier-001", roles=["supplier"], supplier_id=supplier_id)


def _create_data(**kwargs) -> CreateEventData:
    defaults = dict(
        title="New Event",
        event_type=EventType.RFQ,
        category_code="IT",
        currency="USD",
        event_reference="RFQ-2026-NEW",
    )
    defaults.update(kwargs)
    return CreateEventData(**defaults)


# ---------------------------------------------------------------------------
# create_event
# ---------------------------------------------------------------------------

class TestCreateEvent:
    def test_new_event_has_draft_status(self):
        db = _db()
        event = create_event(db, _create_data(), _buyer())

        added_event: SourcingEvent = db.add.call_args_list[0][0][0]
        assert added_event.status == EventStatus.DRAFT.value

    def test_created_by_matches_actor_sub(self):
        db = _db()
        create_event(db, _create_data(), _buyer(sub="cat-manager-42"))

        added_event: SourcingEvent = db.add.call_args_list[0][0][0]
        assert added_event.created_by == "cat-manager-42"

    def test_currency_stored_uppercase(self):
        db = _db()
        create_event(db, _create_data(currency="eur"), _buyer())

        added_event: SourcingEvent = db.add.call_args_list[0][0][0]
        assert added_event.currency == "EUR"

    def test_flush_called_before_audit_log(self):
        """flush() must be called so the PK is available when the audit entry
        references event_id via a FK."""
        db = _db()
        create_event(db, _create_data(), _buyer())

        db.flush.assert_called_once()

    def test_two_db_add_calls_event_and_audit(self):
        db = _db()
        create_event(db, _create_data(), _buyer())

        assert db.add.call_count == 2  # SourcingEvent + EventAuditLog

    def test_commit_called(self):
        db = _db()
        create_event(db, _create_data(), _buyer())

        db.commit.assert_called_once()


# ---------------------------------------------------------------------------
# transition_event — state machine
# ---------------------------------------------------------------------------

class TestTransitionEvent:
    def test_draft_to_published(self):
        db = _db()
        event = _event(status="DRAFT")
        db.get.return_value = event

        transition_event(db, event.event_id, EventStatus.PUBLISHED, _buyer())

        assert event.status == EventStatus.PUBLISHED.value
        db.commit.assert_called_once()

    def test_published_to_bidding_open(self):
        db = _db()
        event = _event(status="PUBLISHED")
        db.get.return_value = event

        transition_event(db, event.event_id, EventStatus.BIDDING_OPEN, _buyer())

        assert event.status == EventStatus.BIDDING_OPEN.value

    def test_bidding_open_to_bidding_closed(self):
        db = _db()
        event = _event(status="BIDDING_OPEN")
        db.get.return_value = event

        transition_event(db, event.event_id, EventStatus.BIDDING_CLOSED, _buyer())

        assert event.status == EventStatus.BIDDING_CLOSED.value

    def test_bidding_closed_to_cancelled(self):
        db = _db()
        event = _event(status="BIDDING_CLOSED")
        db.get.return_value = event

        transition_event(db, event.event_id, EventStatus.CANCELLED, _buyer())

        assert event.status == EventStatus.CANCELLED.value

    def test_draft_cannot_jump_to_bidding_open(self):
        db = _db()
        db.get.return_value = _event(status="DRAFT")

        with pytest.raises(InvalidTransitionError) as exc_info:
            transition_event(db, uuid4(), EventStatus.BIDDING_OPEN, _buyer())

        assert exc_info.value.from_status == "DRAFT"
        assert exc_info.value.to_status == "BIDDING_OPEN"

    def test_awarded_event_has_no_valid_transitions(self):
        db = _db()
        db.get.return_value = _event(status="AWARDED")

        with pytest.raises(InvalidTransitionError):
            transition_event(db, uuid4(), EventStatus.CANCELLED, _buyer())

    def test_non_owner_cannot_transition(self):
        db = _db()
        db.get.return_value = _event(created_by="owner-buyer")

        with pytest.raises(ForbiddenError):
            transition_event(db, uuid4(), EventStatus.PUBLISHED, _buyer(sub="other"))

    def test_event_not_found_raises_not_found(self):
        db = _db()
        db.get.return_value = None

        with pytest.raises(NotFoundError):
            transition_event(db, uuid4(), EventStatus.PUBLISHED, _buyer())

    def test_transition_writes_audit_entry(self):
        db = _db()
        db.get.return_value = _event(status="DRAFT")

        transition_event(db, uuid4(), EventStatus.PUBLISHED, _buyer())

        # db.add is called once for the audit log (event already persisted)
        db.add.assert_called_once()


# ---------------------------------------------------------------------------
# delete_event
# ---------------------------------------------------------------------------

class TestDeleteEvent:
    def test_draft_event_can_be_deleted(self):
        db = _db()
        event = _event(status="DRAFT")
        db.get.return_value = event

        delete_event(db, event.event_id, _buyer())

        db.delete.assert_called_once_with(event)
        db.commit.assert_called_once()

    def test_published_event_cannot_be_deleted(self):
        db = _db()
        db.get.return_value = _event(status="PUBLISHED")

        with pytest.raises(BusinessRuleError) as exc_info:
            delete_event(db, uuid4(), _buyer())

        assert exc_info.value.code == "EVENT_NOT_DELETABLE"

    def test_non_owner_cannot_delete(self):
        db = _db()
        db.get.return_value = _event(created_by="owner")

        with pytest.raises(ForbiddenError):
            delete_event(db, uuid4(), _buyer(sub="interloper"))


# ---------------------------------------------------------------------------
# update_event
# ---------------------------------------------------------------------------

class TestUpdateEvent:
    def test_draft_event_can_be_updated(self):
        db = _db()
        event = _event(status="DRAFT")
        db.get.return_value = event

        update_event(db, event.event_id, UpdateEventData(title="Updated Title"), _buyer())

        assert event.title == "Updated Title"
        db.commit.assert_called_once()

    def test_bidding_open_event_cannot_be_edited(self):
        db = _db()
        db.get.return_value = _event(status="BIDDING_OPEN")

        with pytest.raises(BusinessRuleError) as exc_info:
            update_event(db, uuid4(), UpdateEventData(title="Bad Edit"), _buyer())

        assert exc_info.value.code == "EVENT_NOT_EDITABLE"

    def test_only_provided_fields_are_changed(self):
        db = _db()
        event = _event(status="DRAFT")
        original_category = event.category_code
        db.get.return_value = event

        update_event(db, event.event_id, UpdateEventData(title="New Title"), _buyer())

        assert event.category_code == original_category  # unchanged


# ---------------------------------------------------------------------------
# get_event — supplier visibility scoping
# ---------------------------------------------------------------------------

class TestGetEvent:
    def test_buyer_can_see_any_event(self):
        db = _db()
        event = _event()
        db.get.return_value = event

        result = get_event(db, event.event_id, _buyer())

        assert result is event

    def test_supplier_not_invited_gets_404(self):
        db = _db()
        db.get.return_value = _event()
        db.scalar.return_value = False  # exists() subquery = not invited

        with pytest.raises(NotFoundError):
            get_event(db, uuid4(), _supplier())

    def test_supplier_invited_can_see_event(self):
        db = _db()
        event = _event()
        db.get.return_value = event
        db.scalar.return_value = True  # exists() = invited

        result = get_event(db, event.event_id, _supplier())

        assert result is event
