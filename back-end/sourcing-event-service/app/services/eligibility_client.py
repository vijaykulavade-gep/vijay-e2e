"""HTTP client for the Supplier Master Service (Service A) eligibility gate.

Called at exactly two points:
  1. When a buyer invites a supplier   → invitation_service
  2. When a supplier submits a bid     → bid_service

Contract (from 02-architecture.md):
  GET /api/v1/suppliers/{supplier_id}/eligibility
  Headers: Authorization, X-Internal-Api-Key, X-Correlation-ID
  200 + is_eligible=true  → return EligibilityResponse
  200 + is_eligible=false → raise SupplierIneligibleError
  404                     → raise SupplierNotFoundError
  timeout / 5xx           → raise EligibilityUnavailableError

Resilience: 3-second timeout, exactly 1 retry on TimeoutException.
"""

import logging
from datetime import datetime
from typing import Optional
from uuid import UUID

import httpx
from pydantic import BaseModel

from app.config import get_settings
from app.middleware.correlation_id import get_correlation_id

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Response contract
# ---------------------------------------------------------------------------

class EligibilityResponse(BaseModel):
    supplier_id: UUID
    is_eligible: bool
    status: str
    blocking_reasons: list[str] = []
    categories: list[str] = []
    checked_at: datetime


# ---------------------------------------------------------------------------
# Domain exceptions  (callers catch these; routers map them to HTTP status)
# ---------------------------------------------------------------------------

class SupplierEligibilityError(Exception):
    """Base for all eligibility-check failures."""


class SupplierIneligibleError(SupplierEligibilityError):
    """Supplier is known but does not meet eligibility criteria."""

    def __init__(self, supplier_id: UUID, blocking_reasons: list[str]) -> None:
        self.supplier_id = supplier_id
        self.blocking_reasons = blocking_reasons
        super().__init__(
            f"Supplier {supplier_id} is not eligible — "
            f"blocking reasons: {blocking_reasons}"
        )


class SupplierNotFoundError(SupplierEligibilityError):
    """Supplier ID not found in the Supplier Master Service."""

    def __init__(self, supplier_id: UUID) -> None:
        self.supplier_id = supplier_id
        super().__init__(
            f"Supplier {supplier_id} not found in Supplier Master Service"
        )


class EligibilityUnavailableError(SupplierEligibilityError):
    """Service A is unreachable, timed out, or returned an unexpected error."""

    def __init__(self, reason: str = "service unavailable") -> None:
        self.reason = reason
        super().__init__(f"Eligibility check unavailable: {reason}")


# ---------------------------------------------------------------------------
# Singleton client (initialised once during app startup)
# ---------------------------------------------------------------------------

_client: Optional[httpx.Client] = None


def init_eligibility_client() -> None:
    """Create the shared httpx.Client.  Call once from app lifespan startup."""
    global _client
    settings = get_settings()
    # retries=0 on the transport — timeout retries are handled manually below
    # so that we can log each attempt and honour the spec's "exactly 1 retry" rule.
    _client = httpx.Client(
        base_url=settings.supplier_service_url,
        transport=httpx.HTTPTransport(retries=0),
        timeout=3.0,
        headers={"X-Internal-Api-Key": settings.supplier_service_api_key},
    )
    logger.info(
        "Eligibility HTTP client initialised",
        extra={"supplier_service_url": settings.supplier_service_url},
    )


def close_eligibility_client() -> None:
    """Close the shared client gracefully.  Call from app lifespan shutdown."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
        logger.info("Eligibility HTTP client closed")


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------

def check_eligibility(supplier_id: UUID, bearer_token: str) -> EligibilityResponse:
    """Check supplier eligibility against Service A.

    Args:
        supplier_id:   UUID of the supplier to validate.
        bearer_token:  Raw JWT from the current request — forwarded to Service A
                       in the Authorization header so Service A can log the caller.

    Returns:
        EligibilityResponse if the supplier is eligible.

    Raises:
        SupplierIneligibleError:    Supplier exists but is_eligible=false.
        SupplierNotFoundError:      Service A returned 404.
        EligibilityUnavailableError: Timeout (after 1 retry) or 5xx from Service A.
        RuntimeError:               Client was never initialised.
    """
    if _client is None:
        raise RuntimeError(
            "Eligibility client is not initialised — "
            "call init_eligibility_client() during app startup."
        )

    url = f"/api/v1/suppliers/{supplier_id}/eligibility"
    correlation_id = get_correlation_id()
    headers = {
        "Authorization": f"Bearer {bearer_token}",
        "X-Correlation-ID": correlation_id,
    }

    response = _request_with_one_retry(url, headers, supplier_id, correlation_id)
    return _parse_response(response, supplier_id, correlation_id)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _request_with_one_retry(
    url: str,
    headers: dict,
    supplier_id: UUID,
    correlation_id: str,
) -> httpx.Response:
    """Execute GET with up to 1 retry on TimeoutException.

    The for/else pattern ensures the else-block only runs when the loop
    exhausts all attempts without a successful `break`.
    """
    last_exc: Optional[Exception] = None

    for attempt in range(2):
        try:
            response = _client.get(url, headers=headers)  # type: ignore[union-attr]
            return response
        except httpx.TimeoutException as exc:
            last_exc = exc
            logger.warning(
                "Eligibility check timed out",
                extra={
                    "supplier_id": str(supplier_id),
                    "attempt": attempt + 1,
                    "correlation_id": correlation_id,
                },
            )
        except httpx.HTTPError as exc:
            logger.error(
                "Eligibility check transport error",
                extra={
                    "supplier_id": str(supplier_id),
                    "error": str(exc),
                    "correlation_id": correlation_id,
                },
            )
            raise EligibilityUnavailableError(str(exc)) from exc

    # Both attempts timed out
    logger.error(
        "Eligibility check failed after 1 retry — marking unavailable",
        extra={"supplier_id": str(supplier_id), "correlation_id": correlation_id},
    )
    raise EligibilityUnavailableError("Request timed out after 1 retry") from last_exc


def _parse_response(
    response: httpx.Response,
    supplier_id: UUID,
    correlation_id: str,
) -> EligibilityResponse:
    """Map the HTTP response to a domain result or raise a domain exception."""

    if response.status_code == 404:
        logger.warning(
            "Supplier not found in Supplier Master Service",
            extra={"supplier_id": str(supplier_id), "correlation_id": correlation_id},
        )
        raise SupplierNotFoundError(supplier_id)

    if response.status_code >= 500:
        logger.error(
            "Supplier Master Service returned 5xx",
            extra={
                "supplier_id": str(supplier_id),
                "status_code": response.status_code,
                "correlation_id": correlation_id,
            },
        )
        raise EligibilityUnavailableError(
            f"Supplier Master Service returned HTTP {response.status_code}"
        )

    if response.status_code != 200:
        logger.error(
            "Unexpected status from Supplier Master Service",
            extra={
                "supplier_id": str(supplier_id),
                "status_code": response.status_code,
                "correlation_id": correlation_id,
            },
        )
        raise EligibilityUnavailableError(
            f"Unexpected status {response.status_code}"
        )

    data = EligibilityResponse.model_validate(response.json())

    if not data.is_eligible:
        logger.info(
            "Supplier eligibility check failed",
            extra={
                "supplier_id": str(supplier_id),
                "blocking_reasons": data.blocking_reasons,
                "correlation_id": correlation_id,
            },
        )
        raise SupplierIneligibleError(supplier_id, data.blocking_reasons)

    logger.info(
        "Supplier eligibility confirmed",
        extra={"supplier_id": str(supplier_id), "correlation_id": correlation_id},
    )
    return data
