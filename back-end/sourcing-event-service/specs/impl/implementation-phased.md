# Implementation Plan: Sourcing Event Service (Service B)

## Context

The procurement platform needs a microservice that manages the full lifecycle of sourcing events (RFQ, RFP, Reverse Auction) while enforcing that only verified, compliant suppliers are invited and allowed to bid. This service is a greenfield Python/FastAPI build on a blank project scaffold. It integrates synchronously with the existing Supplier Master Service (Service A, Node.js) for real-time eligibility gating at two critical points: supplier invitation and bid submission.

Constraints from user answers:
- SQL Server Express is already running — deliver app code + Alembic migrations only (no docker-compose)
- Wire to real Service A via `SUPPLIER_SERVICE_URL` + `SUPPLIER_SERVICE_API_KEY` env vars
- Unit tests only (pytest + mocks for DB and HTTP)
- `technical_proposal_url` is a plain string field — no upload handling

---

## Project Structure

```
sourcing-event-service/
├── app/
│   ├── main.py                      # FastAPI app factory, middleware registration, router mounting
│   ├── config.py                    # pydantic-settings: all 13 env vars from spec
│   ├── database.py                  # SQLAlchemy engine (mssql+pyodbc), session factory
│   ├── dependencies.py              # JWT auth dep, get_db dep, correlation ID extractor
│   ├── models/                      # SQLAlchemy ORM models (4 tables)
│   │   ├── event.py
│   │   ├── invitation.py
│   │   ├── bid.py
│   │   └── audit_log.py
│   ├── schemas/                     # Pydantic v2 request/response models
│   │   ├── event.py
│   │   ├── invitation.py
│   │   ├── bid.py
│   │   ├── award.py
│   │   └── common.py                # ErrorResponse, PaginatedResponse
│   ├── routers/
│   │   ├── events.py
│   │   ├── invitations.py
│   │   ├── bids.py
│   │   ├── awards.py
│   │   ├── audit.py
│   │   └── health.py
│   ├── services/
│   │   ├── event_service.py         # Event CRUD + state machine
│   │   ├── invitation_service.py    # Invite, accept/decline/withdraw + eligibility gate
│   │   ├── bid_service.py           # Submit, update, withdraw + eligibility re-check
│   │   ├── award_service.py         # Award event to supplier
│   │   ├── audit_service.py         # Append-only audit log writes
│   │   └── eligibility_client.py   # httpx client for Service A (3s timeout, 1 retry)
│   └── middleware/
│       ├── correlation_id.py        # Inject/propagate X-Correlation-ID on every request
│       └── rate_limiter.py          # Token bucket per JWT sub + role (slowapi)
├── alembic/
│   ├── env.py
│   └── versions/
│       └── 001_initial_schema.py    # All 4 tables + indexes
├── tests/
│   ├── conftest.py                  # TestClient, mock DB session, mock eligibility client
│   ├── unit/
│   │   ├── test_event_service.py
│   │   ├── test_invitation_service.py
│   │   ├── test_bid_service.py
│   │   └── test_eligibility_client.py
│   └── api/
│       ├── test_events_api.py
│       ├── test_invitations_api.py
│       └── test_bids_api.py
├── alembic.ini
├── requirements.txt
├── .env.example
└── Dockerfile
```

---

## Dependencies (requirements.txt)

```
fastapi>=0.111
uvicorn[standard]>=0.29
pydantic>=2.7
pydantic-settings>=2.2
sqlalchemy>=2.0
pyodbc>=5.0
alembic>=1.13
httpx>=0.27           # async HTTP client for Service A
python-jose[cryptography]>=3.3   # JWT validation (RS256/HS256)
slowapi>=0.1.9        # rate limiting
opentelemetry-sdk>=1.24
opentelemetry-instrumentation-fastapi>=0.45b0
prometheus-fastapi-instrumentator>=7.0
pytest>=8.2
pytest-asyncio>=0.23
respx>=0.21           # mock httpx calls in tests
```

---

## Phase 1: Foundation

### 1a. Config (`app/config.py`)
`pydantic-settings` class reading all 13 env vars from spec:
- `DATABASE_URL`, `JWT_PUBLIC_KEY`, `JWT_ISSUER`, `JWT_ALGORITHM`
- `SUPPLIER_SERVICE_URL`, `SUPPLIER_SERVICE_API_KEY`
- `INTERNAL_API_KEY`, `ALLOWED_ORIGINS`, `RATE_LIMIT_*`
- `OTEL_EXPORTER_OTLP_ENDPOINT`, `APP_ENV`, `LOG_LEVEL`

Startup validation raises on missing required vars.

### 1b. Database (`app/database.py`)
- SQLAlchemy engine: `mssql+pyodbc://` connection string
- `SessionLocal` factory; `get_db` FastAPI dependency yields and closes session
- Sync engine (FastAPI runs sync deps in thread pool — stable for SQL Server/pyodbc)

### 1c. ORM Models (`app/models/`)
Four models matching `03-data-model.md` exactly:
- `SourcingEvent` — all columns including `status` as `Enum`, `event_type` as `Enum`
- `EventInvitation` — `eligibility_snapshot` as `Text` (JSON string), `invitation_status` as `Enum`
- `Bid` — `is_withdrawn` as `Boolean`, `eligibility_snapshot` as `Text`
- `EventAuditLog` — `action` as `Enum`, `payload` as `Text`, `correlation_id`

### 1d. Alembic Migration (`alembic/versions/001_initial_schema.py`)
Creates all 4 tables in `sourcing_db` schema with:
- All columns, constraints, and default `NEWID()` for UUID PKs
- All FK constraints (CASCADE) except `supplier_id` (no FK — validated via REST)
- All secondary indexes from spec (composite, filtered where `is_withdrawn = 0`)

### 1e. Correlation ID Middleware (`app/middleware/correlation_id.py`)
- Reads `X-Correlation-ID` from incoming request header; generates UUID v4 if absent
- Stores in `contextvars.ContextVar` for propagation through service layer
- Echoes correlation ID in every response header

### 1f. JWT Auth Dependency (`app/dependencies.py`)
- `get_current_user(token: str = Depends(oauth2_scheme))` → decodes JWT, validates signature (using `JWT_PUBLIC_KEY`), expiry, issuer
- Returns `CurrentUser(sub, roles, supplier_id)` dataclass
- `require_role(*roles)` factory returns a dep that raises `403` if role not in JWT claims

---

## Phase 2: Eligibility Client (`app/services/eligibility_client.py`)

Core integration with Service A. This is the highest-risk component.

```python
async def check_eligibility(supplier_id: UUID, correlation_id: str) -> EligibilityResponse:
    # Headers: Authorization (forward JWT), X-Internal-Api-Key, X-Correlation-ID
    # Timeout: 3 seconds, transport = httpx.AsyncHTTPTransport(retries=1)
    # 200 + is_eligible=True  → return EligibilityResponse
    # 200 + is_eligible=False → raise SupplierIneligibleError(blocking_reasons)
    # 404                     → raise SupplierNotFoundError
    # timeout / 5xx           → raise EligibilityUnavailableError
```

`EligibilityResponse` is a Pydantic model matching the contract in `02-architecture.md`: `supplier_id`, `is_eligible`, `status`, `blocking_reasons`, `categories`, `checked_at`.

Error classes map to HTTP responses in the router error handler:
- `SupplierIneligibleError` → `422` with `SUPPLIER_INELIGIBLE` code + blocking reasons
- `SupplierNotFoundError` → `422` with `SUPPLIER_NOT_FOUND`
- `EligibilityUnavailableError` → `503` with `ELIGIBILITY_CHECK_UNAVAILABLE`

---

## Phase 3: Service Layer

### `event_service.py`
- `create_event(data, actor)` — inserts with `status=DRAFT`, writes `EVENT_CREATED` audit entry
- `get_event(event_id, actor)` — buyers see all; suppliers see only events they're invited to
- `list_events(filters, actor)` — filter by status, category; scope by role
- `transition_event(event_id, new_status, actor)` — validates allowed transition from `03-data-model.md` state machine, updates, audits
- `delete_event(event_id, actor)` — only allowed if `status=DRAFT`; owner only

Valid transitions enforced:
```
DRAFT → PUBLISHED | CANCELLED
PUBLISHED → BIDDING_OPEN | CANCELLED
BIDDING_OPEN → BIDDING_CLOSED
BIDDING_CLOSED → AWARDED | CANCELLED
```

### `invitation_service.py`
- `invite_supplier(event_id, supplier_id, actor)`:
  1. Check event is `PUBLISHED` or `BIDDING_OPEN`
  2. Check no existing invitation (unique constraint)
  3. Call `eligibility_client.check_eligibility()` — hard block on failure
  4. Snapshot eligibility response as JSON
  5. Insert `EventInvitation` with `status=SENT`, snapshot
  6. Append `SUPPLIER_INVITED` audit entry
- `respond_to_invitation(invitation_id, response, actor)` — supplier accepts/declines; scoped to `actor.supplier_id`
- `withdraw_invitation(invitation_id, actor)` — buyer withdraws; sets `status=WITHDRAWN`

### `bid_service.py`
- `submit_bid(event_id, data, actor)`:
  1. Verify event is `BIDDING_OPEN`
  2. Verify invitation exists and `status=ACCEPTED`
  3. Verify no active bid (unique where `is_withdrawn=0`)
  4. Re-check eligibility (not cached) — hard block on failure
  5. Snapshot eligibility response
  6. Insert `Bid` with snapshot
  7. Append `BID_SUBMITTED` audit entry
- `update_bid(bid_id, data, actor)` — only before `bidding_closes_at`; scoped to owner
- `withdraw_bid(bid_id, actor)` — sets `is_withdrawn=1` (soft delete); appends `BID_WITHDRAWN` audit entry
- `list_bids(event_id, actor)` — buyers see all non-withdrawn; suppliers see only their own

### `award_service.py`
- `award_event(event_id, supplier_id, actor)`:
  1. Verify event is `BIDDING_CLOSED`
  2. Verify supplier has an active bid on this event
  3. Set `awarded_to_supplier_id`, `awarded_at`; transition status to `AWARDED`
  4. Append `EVENT_AWARDED` audit entry

### `audit_service.py`
- `log(event_id, action, actor, payload, correlation_id)` — inserts `EventAuditLog`; called by all service methods

---

## Phase 4: API Routers

All routers mount under `/api/v1`. Standard error response shape from spec:
```json
{"code": "...", "message": "...", "details": {}, "correlation_id": "...", "timestamp": "..."}
```

### `routers/events.py`
| Method | Path | Auth |
|--------|------|------|
| POST | `/events` | buyer |
| GET | `/events` | buyer, admin |
| GET | `/events/{event_id}` | buyer, supplier (scoped), admin |
| PATCH | `/events/{event_id}` | buyer (owner) |
| DELETE | `/events/{event_id}` | buyer (owner, DRAFT only) |
| POST | `/events/{event_id}/publish` | buyer (owner) |
| POST | `/events/{event_id}/open-bidding` | buyer (owner) |
| POST | `/events/{event_id}/close-bidding` | buyer (owner) |
| POST | `/events/{event_id}/cancel` | buyer (owner) |

### `routers/invitations.py`
| Method | Path | Auth |
|--------|------|------|
| POST | `/events/{event_id}/invitations` | buyer |
| GET | `/events/{event_id}/invitations` | buyer, admin |
| POST | `/invitations/{invitation_id}/accept` | supplier (scoped) |
| POST | `/invitations/{invitation_id}/decline` | supplier (scoped) |
| DELETE | `/invitations/{invitation_id}` | buyer |

### `routers/bids.py`
| Method | Path | Auth |
|--------|------|------|
| POST | `/events/{event_id}/bids` | supplier (scoped) |
| GET | `/events/{event_id}/bids` | buyer, admin, supplier (own only) |
| GET | `/bids/{bid_id}` | buyer, admin, supplier (own) |
| PATCH | `/bids/{bid_id}` | supplier (owner) |
| DELETE | `/bids/{bid_id}` | supplier (owner) |

### `routers/awards.py`
| Method | Path | Auth |
|--------|------|------|
| POST | `/events/{event_id}/award` | buyer (owner) |
| GET | `/events/{event_id}/award` | buyer, admin |

### `routers/audit.py`
| Method | Path | Auth |
|--------|------|------|
| GET | `/events/{event_id}/audit-log` | buyer (owner), admin |

### `routers/health.py`
| Method | Path | Auth |
|--------|------|------|
| GET | `/health/live` | none |
| GET | `/health/ready` | none — checks DB + Service A reachability |

---

## Phase 5: Cross-Cutting

### Rate Limiting (`app/middleware/rate_limiter.py`)
Using `slowapi` keyed by JWT `sub` claim:
- Supplier bid endpoints: 20 req/min
- Buyer endpoints: 100 req/min
- Invitation endpoints: 50 req/min
- In-memory store (Redis can be wired in by swapping backend)

### Global Exception Handler (`app/main.py`)
Catches all service-layer errors and maps to standard error JSON with `correlation_id` from context var.

### Observability (`app/main.py`)
- `prometheus_fastapi_instrumentator` — exposes `/metrics`
- `opentelemetry-instrumentation-fastapi` — auto-instruments all routes; propagates W3C Trace Context
- Structured JSON logging via stdlib `logging` + custom formatter; `correlation_id` injected into every log record via `logging.Filter`

---

## Phase 6: Unit Tests

### `tests/conftest.py`
- `test_app` fixture: FastAPI TestClient with DB dependency overridden (in-memory mock / MagicMock session)
- `mock_eligibility_client` fixture: `respx` mock that returns configurable eligibility responses
- JWT helper: generates test tokens for each role

### Test Coverage
- `test_event_service.py` — state machine transitions (valid + invalid), ownership checks
- `test_invitation_service.py` — eligibility block scenarios (ineligible, not found, unavailable), duplicate invitation rejection, supplier scoping
- `test_bid_service.py` — bid submission with eligibility re-check, update after deadline, soft delete, one-active-bid constraint
- `test_eligibility_client.py` — timeout → `EligibilityUnavailableError`, 404 → `SupplierNotFoundError`, `is_eligible=false` → `SupplierIneligibleError`
- `test_events_api.py` / `test_invitations_api.py` / `test_bids_api.py` — HTTP 200/201/422/403/503 response shapes

---

## Verification

1. `alembic upgrade head` against the running SQL Server Express instance — verify 4 tables + indexes created
2. `uvicorn app.main:app --reload` — open `/docs` (Swagger UI auto-generated by FastAPI) to manually exercise all endpoints
3. Run `pytest tests/unit/ -v` — all unit tests pass with mocked DB and eligibility client
4. `/health/ready` returns `200` with DB and Service A reachability checks passing
5. Submit a bid with an ineligible supplier — confirm `422` with `blocking_reasons` in response
6. Submit a bid when Service A is unreachable (temporarily wrong URL) — confirm `503` with `ELIGIBILITY_CHECK_UNAVAILABLE`
7. Check `/metrics` endpoint returns Prometheus counters for `http_requests_total` and `eligibility_check_latency`
