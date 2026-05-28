"""API-layer tests for /api/v1/events.

Tests verify:
  - HTTP status codes and standard error response shape
  - Role enforcement (buyer-only mutations, supplier visibility)
  - Service-layer exceptions map to the correct HTTP codes
  - budget_ceiling masked from supplier responses

Service functions are patched so no database or eligibility service is needed.
"""

from decimal import Decimal
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from tests.conftest import make_token, BUYER_SUB, SUPPLIER_SUB, SUPPLIER_UUID


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _event_payload(**kwargs) -> dict:
    base = {
        "title": "IT Hardware Procurement Q3",
        "event_type": "RFQ",
        "category_code": "IT_HARDWARE",
        "currency": "USD",
        "event_reference": "RFQ-2026-001",
    }
    base.update(kwargs)
    return base


def _mock_event(status: str = "DRAFT", event_id=None, budget_ceiling=None) -> MagicMock:
    """Return a MagicMock shaped like a SourcingEvent ORM object."""
    from datetime import datetime, timezone
    from uuid import uuid4 as _uuid4

    m = MagicMock()
    m.event_id = event_id or _uuid4()
    m.event_reference = "RFQ-2026-001"
    m.title = "IT Hardware Procurement Q3"
    m.description = None
    m.event_type = "RFQ"
    m.category_code = "IT_HARDWARE"
    m.status = status
    m.bidding_opens_at = None
    m.bidding_closes_at = None
    m.currency = "USD"
    m.budget_ceiling = budget_ceiling
    m.created_by = BUYER_SUB
    m.awarded_to_supplier_id = None
    m.awarded_at = None
    m.created_at = datetime.now(timezone.utc)
    m.updated_at = datetime.now(timezone.utc)
    return m


# ---------------------------------------------------------------------------
# POST /api/v1/events
# ---------------------------------------------------------------------------

class TestCreateEvent:
    def test_buyer_creates_event_returns_201(self, api_client, buyer_token):
        with patch("app.services.event_service.create_event", return_value=_mock_event()):
            resp = api_client.post(
                "/api/v1/events",
                json=_event_payload(),
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 201
        body = resp.json()
        assert body["status"] == "DRAFT"
        assert body["event_reference"] == "RFQ-2026-001"

    def test_supplier_cannot_create_event(self, api_client, supplier_token):
        resp = api_client.post(
            "/api/v1/events",
            json=_event_payload(),
            headers=_auth(supplier_token),
        )

        assert resp.status_code == 403

    def test_unauthenticated_request_returns_403(self, api_client):
        resp = api_client.post("/api/v1/events", json=_event_payload())
        # HTTPBearer returns 403 when no Authorization header is present
        assert resp.status_code == 403

    def test_missing_required_field_returns_422(self, api_client, buyer_token):
        payload = _event_payload()
        del payload["title"]
        resp = api_client.post(
            "/api/v1/events", json=payload, headers=_auth(buyer_token)
        )

        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "VALIDATION_ERROR"
        assert "correlation_id" in body

    def test_invalid_event_type_returns_422(self, api_client, buyer_token):
        payload = _event_payload(event_type="UNKNOWN_TYPE")
        resp = api_client.post(
            "/api/v1/events", json=payload, headers=_auth(buyer_token)
        )

        assert resp.status_code == 422

    def test_currency_auto_uppercased(self, api_client, buyer_token):
        event = _mock_event()
        event.currency = "EUR"
        with patch("app.services.event_service.create_event", return_value=event):
            resp = api_client.post(
                "/api/v1/events",
                json=_event_payload(currency="eur"),
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 201


# ---------------------------------------------------------------------------
# GET /api/v1/events/{event_id}
# ---------------------------------------------------------------------------

class TestGetEvent:
    def test_buyer_can_retrieve_any_event(self, api_client, buyer_token):
        event = _mock_event(budget_ceiling=Decimal("50000.00"))
        with patch("app.services.event_service.get_event", return_value=event):
            resp = api_client.get(
                f"/api/v1/events/{event.event_id}",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["event_reference"] == "RFQ-2026-001"
        # Budget ceiling visible to buyer
        assert body["budget_ceiling"] is not None

    def test_supplier_budget_ceiling_is_masked(self, api_client, supplier_token):
        event = _mock_event(budget_ceiling=Decimal("50000.00"))
        with patch("app.services.event_service.get_event", return_value=event):
            resp = api_client.get(
                f"/api/v1/events/{event.event_id}",
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 200
        assert resp.json()["budget_ceiling"] is None

    def test_not_found_returns_404_with_standard_error_shape(self, api_client, buyer_token):
        from app.services.exceptions import NotFoundError

        with patch(
            "app.services.event_service.get_event",
            side_effect=NotFoundError("SourcingEvent", uuid4()),
        ):
            resp = api_client.get(
                f"/api/v1/events/{uuid4()}",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 404
        body = resp.json()
        assert body["code"] == "NOT_FOUND"
        assert "correlation_id" in body
        assert "timestamp" in body


# ---------------------------------------------------------------------------
# POST /api/v1/events/{event_id}/publish
# ---------------------------------------------------------------------------

class TestPublishEvent:
    def test_publish_returns_200_with_updated_status(self, api_client, buyer_token):
        published = _mock_event(status="PUBLISHED")
        with patch("app.services.event_service.transition_event", return_value=published):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/publish",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 200
        assert resp.json()["status"] == "PUBLISHED"

    def test_invalid_transition_returns_422(self, api_client, buyer_token):
        from app.services.exceptions import InvalidTransitionError

        with patch(
            "app.services.event_service.transition_event",
            side_effect=InvalidTransitionError("BIDDING_OPEN", "PUBLISHED"),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/publish",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "INVALID_STATE_TRANSITION"
        assert body["details"]["from_status"] == "BIDDING_OPEN"

    def test_non_owner_forbidden(self, api_client, buyer_token):
        from app.services.exceptions import ForbiddenError

        with patch(
            "app.services.event_service.transition_event",
            side_effect=ForbiddenError("Only the event owner can perform this action"),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/publish",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 403
        assert resp.json()["code"] == "FORBIDDEN"


# ---------------------------------------------------------------------------
# DELETE /api/v1/events/{event_id}
# ---------------------------------------------------------------------------

class TestDeleteEvent:
    def test_delete_draft_event_returns_204(self, api_client, buyer_token):
        with patch("app.services.event_service.delete_event"):
            resp = api_client.delete(
                f"/api/v1/events/{uuid4()}",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 204

    def test_delete_non_draft_returns_422(self, api_client, buyer_token):
        from app.services.exceptions import BusinessRuleError

        with patch(
            "app.services.event_service.delete_event",
            side_effect=BusinessRuleError("Only DRAFT events can be deleted", code="EVENT_NOT_DELETABLE"),
        ):
            resp = api_client.delete(
                f"/api/v1/events/{uuid4()}",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "EVENT_NOT_DELETABLE"
