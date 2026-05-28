"""Shared pytest fixtures and helpers.

Environment variables are set at the top of this file — before any app module
is imported — so that pydantic-settings picks them up on first Settings()
instantiation and the lru_cache stays consistent throughout the test run.
"""

import os

# ---------------------------------------------------------------------------
# Test JWT constants — must be set before the first import of app.config
# ---------------------------------------------------------------------------
TEST_JWT_SECRET = "test-hs256-secret-key-only-for-unit-tests"
TEST_JWT_ISSUER = "test-issuer"
TEST_JWT_ALGORITHM = "HS256"

os.environ.update(
    {
        "DATABASE_URL": (
            "mssql+pyodbc://test:test@localhost/test_db"
            "?driver=ODBC+Driver+17+for+SQL+Server"
        ),
        "JWT_PUBLIC_KEY": TEST_JWT_SECRET,
        "JWT_ISSUER": TEST_JWT_ISSUER,
        "JWT_ALGORITHM": TEST_JWT_ALGORITHM,
        "SUPPLIER_SERVICE_URL": "http://mock-service-a",
        "SUPPLIER_SERVICE_API_KEY": "test-internal-key",
        "ALLOWED_ORIGINS": "http://localhost:3001",
    }
)

# ---------------------------------------------------------------------------
# Standard library / third-party imports (after env vars are set)
# ---------------------------------------------------------------------------
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from jose import jwt as jose_jwt

# ---------------------------------------------------------------------------
# Well-known test identities
# ---------------------------------------------------------------------------
BUYER_SUB = "buyer-001"
SUPPLIER_SUB = "supplier-001"
SUPPLIER_UUID = "550e8400-e29b-41d4-a716-446655440001"
ADMIN_SUB = "admin-001"


# ---------------------------------------------------------------------------
# Token factory
# ---------------------------------------------------------------------------

def make_token(
    sub: str,
    roles: list[str],
    supplier_id: str | None = None,
) -> str:
    """Generate a signed HS256 JWT valid for 1 hour."""
    payload: dict = {
        "sub": sub,
        "roles": roles,
        "name": "Test User",
        "email": f"{sub}@test.com",
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        "iss": TEST_JWT_ISSUER,
    }
    if supplier_id:
        payload["supplier_id"] = supplier_id
    return jose_jwt.encode(payload, TEST_JWT_SECRET, algorithm=TEST_JWT_ALGORITHM)


# ---------------------------------------------------------------------------
# Token fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def buyer_token() -> str:
    return make_token(BUYER_SUB, ["buyer"])


@pytest.fixture
def supplier_token() -> str:
    return make_token(SUPPLIER_SUB, ["supplier"], supplier_id=SUPPLIER_UUID)


@pytest.fixture
def admin_token() -> str:
    return make_token(ADMIN_SUB, ["admin"])


# ---------------------------------------------------------------------------
# CurrentUser fixtures  (for direct service-layer tests)
# ---------------------------------------------------------------------------

@pytest.fixture
def buyer_actor():
    from app.dependencies import CurrentUser

    return CurrentUser(sub=BUYER_SUB, roles=["buyer"])


@pytest.fixture
def supplier_actor():
    from app.dependencies import CurrentUser

    return CurrentUser(sub=SUPPLIER_SUB, roles=["supplier"], supplier_id=SUPPLIER_UUID)


@pytest.fixture
def admin_actor():
    from app.dependencies import CurrentUser

    return CurrentUser(sub=ADMIN_SUB, roles=["admin"])


# ---------------------------------------------------------------------------
# Mock SQLAlchemy Session
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db() -> MagicMock:
    """MagicMock preconfigured to behave like a SQLAlchemy Session.

    Tests that need specific return values should set:
        mock_db.get.return_value = <orm object>
        mock_db.scalar.return_value = <value>
        mock_db.scalars.return_value.all.return_value = [<objects>]
    """
    db = MagicMock()
    db.get.return_value = None
    db.scalar.return_value = None
    db.scalars.return_value.all.return_value = []
    return db


# ---------------------------------------------------------------------------
# API TestClient  (DB overridden, observability skipped)
# ---------------------------------------------------------------------------

@pytest.fixture
def api_client(mock_db) -> TestClient:
    """FastAPI TestClient with:
    - DB dependency replaced by mock_db
    - Prometheus / OpenTelemetry setup skipped (no side-effects in tests)
    - Settings cache cleared so test env vars are respected
    """
    from unittest.mock import patch

    from app.config import get_settings

    get_settings.cache_clear()

    with patch("app.observability.setup_tracing"), patch(
        "app.observability.setup_metrics"
    ):
        from app.database import get_db
        from app.main import create_app

        app = create_app()

    app.dependency_overrides[get_db] = lambda: mock_db

    client = TestClient(app, raise_server_exceptions=False)
    yield client

    app.dependency_overrides.clear()
    get_settings.cache_clear()
