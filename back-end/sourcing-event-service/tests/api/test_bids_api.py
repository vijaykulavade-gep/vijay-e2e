"""API-layer tests for bid endpoints.

Key coverage:
  - 201 on successful bid submission
  - 422 for all pre-flight failures (event not open, no invitation, duplicate, currency mismatch)
  - 503 when eligibility service is unavailable
  - eligibility_snapshot masked from supplier responses
  - 204 on bid withdrawal
"""

from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest

from tests.conftest import make_token, SUPPLIER_UUID, SUPPLIER_SUB


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _bid_payload(**kwargs) -> dict:
    base = {"bid_amount": "5000.00", "currency": "USD"}
    base.update(kwargs)
    return base


def _mock_bid(is_withdrawn: bool = False) -> object:
    from unittest.mock import MagicMock

    m = MagicMock()
    m.bid_id = uuid4()
    m.event_id = uuid4()
    m.supplier_id = SUPPLIER_UUID
    m.invitation_id = uuid4()
    m.bid_amount = Decimal("5000.00")
    m.currency = "USD"
    m.technical_proposal_url = None
    m.notes = None
    m.is_withdrawn = is_withdrawn
    m.eligibility_snapshot = (
        '{"supplier_id":"abc","is_eligible":true,"status":"APPROVED",'
        '"blocking_reasons":[],"categories":[],"checked_at":"2026-05-28T10:00:00Z"}'
    )
    m.submitted_at = datetime.now(timezone.utc)
    m.updated_at = datetime.now(timezone.utc)
    return m


# ---------------------------------------------------------------------------
# POST /api/v1/events/{event_id}/bids
# ---------------------------------------------------------------------------

class TestSubmitBid:
    def test_supplier_submits_bid_returns_201(self, api_client, supplier_token):
        bid = _mock_bid()
        with patch("app.services.bid_service.submit_bid", return_value=bid):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 201
        body = resp.json()
        assert body["bid_amount"] == "5000.00"
        assert body["currency"] == "USD"
        assert body["is_withdrawn"] is False
        # Snapshot masked for supplier
        assert body["eligibility_snapshot"] is None

    def test_buyer_cannot_submit_bid(self, api_client, buyer_token):
        resp = api_client.post(
            f"/api/v1/events/{uuid4()}/bids",
            json=_bid_payload(),
            headers=_auth(buyer_token),
        )
        assert resp.status_code == 403

    def test_event_not_open_returns_422(self, api_client, supplier_token):
        from app.services.exceptions import BusinessRuleError

        with patch(
            "app.services.bid_service.submit_bid",
            side_effect=BusinessRuleError(
                "Bids can only be submitted when BIDDING_OPEN",
                code="EVENT_NOT_OPEN_FOR_BIDDING",
            ),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "EVENT_NOT_OPEN_FOR_BIDDING"

    def test_no_accepted_invitation_returns_422(self, api_client, supplier_token):
        from app.services.exceptions import BusinessRuleError

        with patch(
            "app.services.bid_service.submit_bid",
            side_effect=BusinessRuleError(
                "Must have accepted invitation", code="INVITATION_NOT_ACCEPTED"
            ),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "INVITATION_NOT_ACCEPTED"

    def test_duplicate_bid_returns_409(self, api_client, supplier_token):
        from app.services.exceptions import ConflictError

        with patch(
            "app.services.bid_service.submit_bid",
            side_effect=ConflictError("Already have active bid", code="BID_ALREADY_EXISTS"),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 409
        assert resp.json()["code"] == "BID_ALREADY_EXISTS"

    def test_currency_mismatch_returns_422(self, api_client, supplier_token):
        from app.services.exceptions import BusinessRuleError

        with patch(
            "app.services.bid_service.submit_bid",
            side_effect=BusinessRuleError(
                "Bid currency 'USD' must match event currency 'EUR'",
                code="CURRENCY_MISMATCH",
            ),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "CURRENCY_MISMATCH"

    def test_eligibility_unavailable_returns_503(self, api_client, supplier_token):
        from app.services.eligibility_client import EligibilityUnavailableError

        with patch(
            "app.services.bid_service.submit_bid",
            side_effect=EligibilityUnavailableError("timeout after 1 retry"),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 503
        body = resp.json()
        assert body["code"] == "ELIGIBILITY_CHECK_UNAVAILABLE"
        assert "correlation_id" in body

    def test_ineligible_supplier_returns_422_with_blocking_reasons(
        self, api_client, supplier_token
    ):
        from app.services.eligibility_client import SupplierIneligibleError

        with patch(
            "app.services.bid_service.submit_bid",
            side_effect=SupplierIneligibleError(
                uuid4(), ["MISSING_BANKING_INFO", "SUSPENDED"]
            ),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/bids",
                json=_bid_payload(),
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "SUPPLIER_INELIGIBLE"
        assert "MISSING_BANKING_INFO" in body["details"]["blocking_reasons"]


# ---------------------------------------------------------------------------
# PATCH /api/v1/bids/{bid_id}
# ---------------------------------------------------------------------------

class TestUpdateBid:
    def test_update_bid_returns_200(self, api_client, supplier_token):
        bid = _mock_bid()
        bid.bid_amount = Decimal("9000.00")
        with patch("app.services.bid_service.update_bid", return_value=bid):
            resp = api_client.patch(
                f"/api/v1/bids/{uuid4()}",
                json={"bid_amount": "9000.00"},
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 200
        assert resp.json()["bid_amount"] == "9000.00"

    def test_update_after_deadline_returns_422(self, api_client, supplier_token):
        from app.services.exceptions import BusinessRuleError

        with patch(
            "app.services.bid_service.update_bid",
            side_effect=BusinessRuleError(
                "Bidding deadline has passed", code="BIDDING_DEADLINE_PASSED"
            ),
        ):
            resp = api_client.patch(
                f"/api/v1/bids/{uuid4()}",
                json={"bid_amount": "100.00"},
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "BIDDING_DEADLINE_PASSED"

    def test_buyer_cannot_update_bid(self, api_client, buyer_token):
        resp = api_client.patch(
            f"/api/v1/bids/{uuid4()}",
            json={"bid_amount": "100.00"},
            headers=_auth(buyer_token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# DELETE /api/v1/bids/{bid_id}
# ---------------------------------------------------------------------------

class TestWithdrawBid:
    def test_withdraw_bid_returns_204(self, api_client, supplier_token):
        with patch("app.services.bid_service.withdraw_bid"):
            resp = api_client.delete(
                f"/api/v1/bids/{uuid4()}",
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 204

    def test_withdraw_already_withdrawn_returns_422(self, api_client, supplier_token):
        from app.services.exceptions import BusinessRuleError

        with patch(
            "app.services.bid_service.withdraw_bid",
            side_effect=BusinessRuleError(
                "Bid already withdrawn", code="BID_ALREADY_WITHDRAWN"
            ),
        ):
            resp = api_client.delete(
                f"/api/v1/bids/{uuid4()}",
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "BID_ALREADY_WITHDRAWN"


# ---------------------------------------------------------------------------
# GET /api/v1/events/{event_id}/bids
# ---------------------------------------------------------------------------

class TestListBids:
    def test_buyer_sees_eligibility_snapshot_in_bid_list(self, api_client, buyer_token):
        bid = _mock_bid()
        with patch("app.services.bid_service.list_bids", return_value=[bid]):
            resp = api_client.get(
                f"/api/v1/events/{uuid4()}/bids",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 1
        assert body[0]["eligibility_snapshot"] is not None

    def test_supplier_snapshot_masked_in_bid_list(self, api_client, supplier_token):
        bid = _mock_bid()
        with patch("app.services.bid_service.list_bids", return_value=[bid]):
            resp = api_client.get(
                f"/api/v1/events/{uuid4()}/bids",
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 200
        assert resp.json()[0]["eligibility_snapshot"] is None
