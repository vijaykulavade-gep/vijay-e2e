"""Token-bucket rate limiting via slowapi, keyed by JWT sub claim.

Limits (matching app/config.py defaults, overridable via env vars):
  - Buyer endpoints:          RATE_LIMIT_BUYER        (default 100 req/min)
  - Supplier bid endpoints:   RATE_LIMIT_SUPPLIER_BIDS (default  20 req/min)
  - Invitation endpoints:     RATE_LIMIT_INVITATIONS  (default  50 req/min)

Key function: extracts `sub` from the JWT without re-validating the signature
(fast path for rate-limit bucketing). Falls back to remote IP if unparsable.
"""

from slowapi import Limiter
from starlette.requests import Request


def _jwt_sub_key(request: Request) -> str:
    """Return the JWT `sub` claim as the rate-limit bucket key.

    Intentionally skips signature verification — we only need the sub claim
    for bucketing, not for authentication.  The real auth check happens inside
    `get_current_user()`.
    """
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        try:
            from jose.jwt import get_unverified_claims

            claims = get_unverified_claims(auth[7:])
            sub = claims.get("sub")
            if sub:
                return sub
        except Exception:
            pass

    return request.client.host if request.client else "unknown"


limiter = Limiter(key_func=_jwt_sub_key)

# ---------------------------------------------------------------------------
# Limit-string constants — read from config at first access (lru_cache).
# These functions are passed directly to @limiter.limit() as callables so
# that the actual env-var values are respected at runtime.
# ---------------------------------------------------------------------------


def buyer_limit() -> str:
    from app.config import get_settings

    return f"{get_settings().rate_limit_buyer}/minute"


def bid_limit() -> str:
    from app.config import get_settings

    return f"{get_settings().rate_limit_supplier_bids}/minute"


def invitation_limit() -> str:
    from app.config import get_settings

    return f"{get_settings().rate_limit_invitations}/minute"
