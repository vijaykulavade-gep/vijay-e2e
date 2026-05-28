"""API-layer tests for invitation endpoints.

Key coverage:
  - 201 on successful invite
  - 422 SUPPLIER_INELIGIBLE with blocking_reasons in response details
  - 503 ELIGIBILITY_CHECK_UNAVAILABLE
  - 422 SUPPLIER_NOT_FOUND
  - 409 INVITATION_ALREADY_EXISTS
  - Supplier accept/decline returns 200
  - eligibility_snapshot masked from supplier responses
"""

from datetime import datetime, timezone
from unittest.mock import patch
from uuid import uuid4

import pytest

from tests.conftest import make_token, BUYER_SUB, SUPPLIER_UUID


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _mock_invitation(status: str = "SENT", supplier_id=None) -> object:
    from unittest.mock import MagicMock

    m = MagicMock()
    m.invitation_id = uuid4()
    m.event_id = uuid4()
    m.supplier_id = supplier_id or uuid4()
    m.invitation_status = status
    m.invited_at = datetime.now(timezone.utc)
    m.responded_at = None
    m.invited_by = BUYER_SUB
    m.eligibility_snapshot = (
        '{"supplier_id":"abc","is_eligible":true,"status":"APPROVED",'
        '"blocking_reasons":[],"categories":[],"checked_at":"2026-05-28T10:00:00Z"}'
    )
    return m


# ---------------------------------------------------------------------------
# POST /api/v1/events/{event_id}/invitations
# ---------------------------------------------------------------------------

class TestInviteSupplier:
    def test_buyer_invites_supplier_returns_201(self, api_client, buyer_token):
        inv = _mock_invitation()
        with patch("app.services.invitation_service.invite_supplier", return_value=inv):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/invitations",
                json={"supplier_id": str(uuid4())},
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 201
        body = resp.json()
        assert body["invitation_status"] == "SENT"
        # eligibility_snapshot visible to buyer
        assert body["eligibility_snapshot"] is not None

    def test_ineligible_supplier_returns_422_with_blocking_reasons(
        self, api_client, buyer_token
    ):
        from app.services.eligibility_client import SupplierIneligibleError

        supplier_id = uuid4()
        with patch(
            "app.services.invitation_service.invite_supplier",
            side_effect=SupplierIneligibleError(
                supplier_id, ["SUSPENDED", "EXPIRED_COMPLIANCE_DOCUMENT"]
            ),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/invitations",
                json={"supplier_id": str(supplier_id)},
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 422
        body = resp.json()
        assert body["code"] == "SUPPLIER_INELIGIBLE"
        assert "SUSPENDED" in body["details"]["blocking_reasons"]
        assert str(supplier_id) in body["details"]["supplier_id"]

    def test_supplier_not_found_returns_422(self, api_client, buyer_token):
        from app.services.eligibility_client import SupplierNotFoundError

        supplier_id = uuid4()
        with patch(
            "app.services.invitation_service.invite_supplier",
            side_effect=SupplierNotFoundError(supplier_id),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/invitations",
                json={"supplier_id": str(supplier_id)},
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 422
        assert resp.json()["code"] == "SUPPLIER_NOT_FOUND"

    def test_eligibility_unavailable_returns_503(self, api_client, buyer_token):
        from app.services.eligibility_client import EligibilityUnavailableError

        with patch(
            "app.services.invitation_service.invite_supplier",
            side_effect=EligibilityUnavailableError("timeout after 1 retry"),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/invitations",
                json={"supplier_id": str(uuid4())},
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 503
        body = resp.json()
        assert body["code"] == "ELIGIBILITY_CHECK_UNAVAILABLE"
        assert "correlation_id" in body

    def test_duplicate_invitation_returns_409(self, api_client, buyer_token):
        from app.services.exceptions import ConflictError

        with patch(
            "app.services.invitation_service.invite_supplier",
            side_effect=ConflictError(
                "Supplier already invited", code="INVITATION_ALREADY_EXISTS"
            ),
        ):
            resp = api_client.post(
                f"/api/v1/events/{uuid4()}/invitations",
                json={"supplier_id": str(uuid4())},
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 409
        assert resp.json()["code"] == "INVITATION_ALREADY_EXISTS"

    def test_supplier_role_cannot_invite(self, api_client, supplier_token):
        resp = api_client.post(
            f"/api/v1/events/{uuid4()}/invitations",
            json={"supplier_id": str(uuid4())},
            headers=_auth(supplier_token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# GET /api/v1/events/{event_id}/invitations
# ---------------------------------------------------------------------------

class TestListInvitations:
    def test_buyer_sees_eligibility_snapshot(self, api_client, buyer_token):
        inv = _mock_invitation()
        with patch(
            "app.services.invitation_service.list_invitations", return_value=[inv]
        ):
            resp = api_client.get(
                f"/api/v1/events/{uuid4()}/invitations",
                headers=_auth(buyer_token),
            )

        assert resp.status_code == 200
        body = resp.json()
        assert len(body) == 1
        assert body[0]["eligibility_snapshot"] is not None


# ---------------------------------------------------------------------------
# POST /api/v1/invitations/{invitation_id}/accept
# ---------------------------------------------------------------------------

class TestAcceptInvitation:
    def test_supplier_accepts_returns_200(self, api_client, supplier_token):
        inv = _mock_invitation(status="ACCEPTED")
        inv.supplier_id = SUPPLIER_UUID  # matches the supplier JWT claim

        with patch(
            "app.services.invitation_service.respond_to_invitation", return_value=inv
        ):
            resp = api_client.post(
                f"/api/v1/invitations/{uuid4()}/accept",
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["invitation_status"] == "ACCEPTED"
        # Snapshot masked for supplier
        assert body["eligibility_snapshot"] is None

    def test_buyer_role_cannot_accept_invitation(self, api_client, buyer_token):
        resp = api_client.post(
            f"/api/v1/invitations/{uuid4()}/accept",
            headers=_auth(buyer_token),
        )
        assert resp.status_code == 403


# ---------------------------------------------------------------------------
# POST /api/v1/invitations/{invitation_id}/decline
# ---------------------------------------------------------------------------

class TestDeclineInvitation:
    def test_supplier_declines_returns_200(self, api_client, supplier_token):
        inv = _mock_invitation(status="DECLINED")
        inv.supplier_id = SUPPLIER_UUID

        with patch(
            "app.services.invitation_service.respond_to_invitation", return_value=inv
        ):
            resp = api_client.post(
                f"/api/v1/invitations/{uuid4()}/decline",
                headers=_auth(supplier_token),
            )

        assert resp.status_code == 200
        assert resp.json()["invitation_status"] == "DECLINED"
