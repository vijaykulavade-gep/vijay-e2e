"""Unit tests for the eligibility HTTP client.

All tests patch `_client` (the singleton httpx.Client) to avoid any real
network traffic.  The retry logic and error-mapping are the main focus.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx
import pytest

from app.services.eligibility_client import (
    EligibilityUnavailableError,
    SupplierIneligibleError,
    SupplierNotFoundError,
    check_eligibility,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ok_payload(supplier_id, is_eligible=True, blocking_reasons=None):
    return {
        "supplier_id": str(supplier_id),
        "is_eligible": is_eligible,
        "status": "APPROVED" if is_eligible else "SUSPENDED",
        "blocking_reasons": blocking_reasons or [],
        "categories": ["IT_HARDWARE"],
        "checked_at": "2026-05-28T10:00:00+00:00",
    }


def _mock_response(status_code: int, json_data: dict | None = None) -> MagicMock:
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.json.return_value = json_data or {}
    return resp


# ---------------------------------------------------------------------------
# Success path
# ---------------------------------------------------------------------------

class TestSuccessPath:
    def test_returns_eligibility_response_when_eligible(self):
        supplier_id = uuid4()
        resp = _mock_response(200, _ok_payload(supplier_id))

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = resp
            result = check_eligibility(supplier_id, "bearer-token")

        assert result.is_eligible is True
        assert result.supplier_id == supplier_id
        assert result.status == "APPROVED"

    def test_forwards_bearer_and_correlation_headers(self):
        supplier_id = uuid4()
        resp = _mock_response(200, _ok_payload(supplier_id))

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = resp
            check_eligibility(supplier_id, "my-jwt-token")

        _, kwargs = mock_client.get.call_args
        headers = kwargs["headers"]
        assert headers["Authorization"] == "Bearer my-jwt-token"
        assert "X-Correlation-ID" in headers

    def test_calls_correct_url_path(self):
        supplier_id = uuid4()
        resp = _mock_response(200, _ok_payload(supplier_id))

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = resp
            check_eligibility(supplier_id, "token")

        url_arg = mock_client.get.call_args[0][0]
        assert str(supplier_id) in url_arg
        assert "eligibility" in url_arg


# ---------------------------------------------------------------------------
# Ineligible supplier
# ---------------------------------------------------------------------------

class TestIneligibleSupplier:
    def test_raises_supplier_ineligible_error(self):
        supplier_id = uuid4()
        resp = _mock_response(
            200,
            _ok_payload(supplier_id, is_eligible=False, blocking_reasons=["SUSPENDED"]),
        )

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = resp

            with pytest.raises(SupplierIneligibleError) as exc_info:
                check_eligibility(supplier_id, "token")

        assert exc_info.value.supplier_id == supplier_id
        assert exc_info.value.blocking_reasons == ["SUSPENDED"]

    def test_multiple_blocking_reasons_all_propagated(self):
        supplier_id = uuid4()
        reasons = ["EXPIRED_COMPLIANCE_DOCUMENT", "MISSING_BANKING_INFO"]
        resp = _mock_response(
            200,
            _ok_payload(supplier_id, is_eligible=False, blocking_reasons=reasons),
        )

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = resp

            with pytest.raises(SupplierIneligibleError) as exc_info:
                check_eligibility(supplier_id, "token")

        assert exc_info.value.blocking_reasons == reasons


# ---------------------------------------------------------------------------
# Supplier not found
# ---------------------------------------------------------------------------

class TestSupplierNotFound:
    def test_404_raises_supplier_not_found_error(self):
        supplier_id = uuid4()
        resp = _mock_response(404)

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = resp

            with pytest.raises(SupplierNotFoundError) as exc_info:
                check_eligibility(supplier_id, "token")

        assert exc_info.value.supplier_id == supplier_id


# ---------------------------------------------------------------------------
# Service unavailable
# ---------------------------------------------------------------------------

class TestServiceUnavailable:
    def test_5xx_raises_eligibility_unavailable_error(self):
        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.return_value = _mock_response(503)

            with pytest.raises(EligibilityUnavailableError):
                check_eligibility(uuid4(), "token")

    def test_transport_error_raises_eligibility_unavailable_error(self):
        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.side_effect = httpx.HTTPError("connection refused")

            with pytest.raises(EligibilityUnavailableError):
                check_eligibility(uuid4(), "token")

    def test_timeout_retries_exactly_once_then_raises(self):
        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.side_effect = httpx.TimeoutException("timed out")

            with pytest.raises(EligibilityUnavailableError) as exc_info:
                check_eligibility(uuid4(), "token")

        assert mock_client.get.call_count == 2  # initial + 1 retry
        assert "retry" in str(exc_info.value).lower()

    def test_timeout_on_first_attempt_success_on_retry(self):
        """Single timeout is recoverable — the retry should succeed."""
        supplier_id = uuid4()
        success_resp = _mock_response(200, _ok_payload(supplier_id))

        with patch("app.services.eligibility_client._client") as mock_client:
            mock_client.get.side_effect = [
                httpx.TimeoutException("timed out"),
                success_resp,
            ]

            result = check_eligibility(supplier_id, "token")

        assert result.is_eligible is True
        assert mock_client.get.call_count == 2


# ---------------------------------------------------------------------------
# Client not initialized
# ---------------------------------------------------------------------------

class TestClientNotInitialized:
    def test_raises_runtime_error_when_client_is_none(self):
        with patch("app.services.eligibility_client._client", None):
            with pytest.raises(RuntimeError, match="not initialised"):
                check_eligibility(uuid4(), "token")
