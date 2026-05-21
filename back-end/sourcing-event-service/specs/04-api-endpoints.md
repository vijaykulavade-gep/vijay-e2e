# Sourcing Event Service — API Endpoints

> **Service:** Sourcing Event Service (Service B)  
> **Technology Stack:** Python / FastAPI  
> **Base URL:** `/api/v1`  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [API Overview](#api-overview)
2. [Sourcing Events](#sourcing-events)
3. [Supplier Invitations](#supplier-invitations)
4. [Bid Submission](#bid-submission)
5. [Award Decision](#award-decision)
6. [Audit Trail](#audit-trail)
7. [Health Endpoints](#health-endpoints)
8. [Error Response Format](#error-response-format)

---

## API Overview

### Authentication

All endpoints (except `/health/*`) require a valid JWT token passed in the `Authorization` header:

```http
Authorization: Bearer <jwt_token>
```

### Correlation ID

All requests should include an `X-Correlation-ID` header for distributed tracing:

```http
X-Correlation-ID: <uuid>
```

If not provided, the service will generate one and include it in the response headers.

### API Documentation

- **Swagger UI:** Available at `GET /docs`
- **OpenAPI Spec:** Available at `GET /openapi.json`

---

## Sourcing Events

### Create Event

Create a new sourcing event in `DRAFT` status.

**Endpoint:** `POST /events`  
**Role(s):** `buyer`

**Request Body:**

```json
{
  "event_reference": "RFQ-2026-0045",
  "title": "Enterprise Software Licenses",
  "description": "Annual renewal of Microsoft 365 licenses for 5,000 users",
  "event_type": "RFQ",
  "category_code": "SOFTWARE_LICENSES",
  "bidding_opens_at": "2026-06-01T09:00:00Z",
  "bidding_closes_at": "2026-06-15T17:00:00Z",
  "currency": "USD",
  "budget_ceiling": 500000.00
}
```

**Response:** `201 Created`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "event_reference": "RFQ-2026-0045",
  "title": "Enterprise Software Licenses",
  "status": "DRAFT",
  "created_at": "2026-05-13T10:00:00Z",
  "created_by": "jane.smith@company.com"
}
```

---

### List Events

Retrieve a paginated list of events. Supports filtering by status and category.

**Endpoint:** `GET /events`  
**Role(s):** `buyer`, `admin`

**Query Parameters:**

| Parameter | Type | Required | Description |
|---|---|---|---|
| `status` | string | No | Filter by event status (e.g., `DRAFT`, `PUBLISHED`, `BIDDING_OPEN`) |
| `category_code` | string | No | Filter by procurement category |
| `created_by` | string | No | Filter by creator identity |
| `page` | integer | No | Page number (default: 1) |
| `page_size` | integer | No | Items per page (default: 20, max: 100) |

**Response:** `200 OK`

```json
{
  "events": [
    {
      "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
      "event_reference": "RFQ-2026-0045",
      "title": "Enterprise Software Licenses",
      "status": "PUBLISHED",
      "event_type": "RFQ",
      "category_code": "SOFTWARE_LICENSES",
      "bidding_opens_at": "2026-06-01T09:00:00Z",
      "bidding_closes_at": "2026-06-15T17:00:00Z",
      "created_at": "2026-05-13T10:00:00Z"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 45,
    "total_pages": 3
  }
}
```

---

### Get Event Details

Retrieve full details of a specific event.

**Endpoint:** `GET /events/{event_id}`  
**Role(s):** `buyer`, `admin`, `supplier` (suppliers can only view events they are invited to)

**Response:** `200 OK`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "event_reference": "RFQ-2026-0045",
  "title": "Enterprise Software Licenses",
  "description": "Annual renewal of Microsoft 365 licenses for 5,000 users",
  "event_type": "RFQ",
  "category_code": "SOFTWARE_LICENSES",
  "status": "BIDDING_OPEN",
  "bidding_opens_at": "2026-06-01T09:00:00Z",
  "bidding_closes_at": "2026-06-15T17:00:00Z",
  "currency": "USD",
  "budget_ceiling": 500000.00,
  "created_by": "jane.smith@company.com",
  "awarded_to_supplier_id": null,
  "awarded_at": null,
  "created_at": "2026-05-13T10:00:00Z",
  "updated_at": "2026-06-01T09:00:00Z"
}
```

---

### Update Event

Update event metadata. Only allowed when event is in `DRAFT` status.

**Endpoint:** `PATCH /events/{event_id}`  
**Role(s):** `buyer`

**Request Body (partial update):**

```json
{
  "title": "Enterprise Software Licenses - Updated",
  "budget_ceiling": 550000.00
}
```

**Response:** `200 OK`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "event_reference": "RFQ-2026-0045",
  "title": "Enterprise Software Licenses - Updated",
  "status": "DRAFT",
  "updated_at": "2026-05-13T11:00:00Z"
}
```

**Error Cases:**

- `422 Unprocessable Entity` if event is not in `DRAFT` status

---

### Transition Event Status

Transition event to a new status following the state machine rules.

**Endpoint:** `PATCH /events/{event_id}/status`  
**Role(s):** `buyer`

**Request Body:**

```json
{
  "new_status": "PUBLISHED"
}
```

**Response:** `200 OK`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "status": "PUBLISHED",
  "transitioned_at": "2026-05-13T12:00:00Z"
}
```

**Valid Transitions:**

| From Status | To Status |
|---|---|
| `DRAFT` | `PUBLISHED`, `CANCELLED` |
| `PUBLISHED` | `BIDDING_OPEN`, `CANCELLED` |
| `BIDDING_OPEN` | `BIDDING_CLOSED` |
| `BIDDING_CLOSED` | `AWARDED`, `CANCELLED` |

**Error Cases:**

- `422 Unprocessable Entity` with `INVALID_STATE_TRANSITION` if transition is not allowed

---

### Cancel Event

Soft-cancel an event (only in `DRAFT` status).

**Endpoint:** `DELETE /events/{event_id}`  
**Role(s):** `buyer`

**Response:** `204 No Content`

**Error Cases:**

- `422 Unprocessable Entity` if event is not in `DRAFT` status

---

## Supplier Invitations

### Invite Supplier

Invite a supplier to participate in an event. Triggers real-time eligibility check against the Supplier Master Service.

**Endpoint:** `POST /events/{event_id}/invitations`  
**Role(s):** `buyer`

**Request Body:**

```json
{
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
}
```

**Response:** `201 Created`

```json
{
  "invitation_id": "9b7d8c3a-1234-5678-9abc-def012345678",
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "invitation_status": "SENT",
  "eligibility_snapshot": {
    "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "is_eligible": true,
    "status": "APPROVED",
    "blocking_reasons": [],
    "categories": ["SOFTWARE_LICENSES"],
    "checked_at": "2026-05-13T12:00:00Z"
  },
  "invited_at": "2026-05-13T12:00:00Z",
  "invited_by": "jane.smith@company.com"
}
```

**Error Cases:**

- `422 Unprocessable Entity` with `SUPPLIER_NOT_ELIGIBLE` if eligibility check fails
- `503 Service Unavailable` with `ELIGIBILITY_CHECK_UNAVAILABLE` if Supplier Master Service is unreachable
- `409 Conflict` with `DUPLICATE_INVITATION` if supplier is already invited to this event

---

### List Event Invitations

Retrieve all invitations for a specific event.

**Endpoint:** `GET /events/{event_id}/invitations`  
**Role(s):** `buyer`, `admin`

**Response:** `200 OK`

```json
{
  "invitations": [
    {
      "invitation_id": "9b7d8c3a-1234-5678-9abc-def012345678",
      "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
      "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "invitation_status": "ACCEPTED",
      "invited_at": "2026-05-13T12:00:00Z",
      "responded_at": "2026-05-14T09:00:00Z"
    }
  ]
}
```

---

### Accept or Decline Invitation

Supplier responds to an invitation.

**Endpoint:** `PATCH /events/{event_id}/invitations/{invitation_id}`  
**Role(s):** `supplier`

**Request Body:**

```json
{
  "invitation_status": "ACCEPTED"
}
```

Valid values: `ACCEPTED`, `DECLINED`

**Response:** `200 OK`

```json
{
  "invitation_id": "9b7d8c3a-1234-5678-9abc-def012345678",
  "invitation_status": "ACCEPTED",
  "responded_at": "2026-05-14T09:00:00Z"
}
```

**Authorization:**

- Suppliers can only respond to invitations where `supplier_id` matches their JWT claim

---

### Withdraw Invitation

Buyer withdraws an invitation.

**Endpoint:** `DELETE /events/{event_id}/invitations/{invitation_id}`  
**Role(s):** `buyer`

**Response:** `204 No Content`

---

## Bid Submission

### Submit Bid

Submit a bid for an event. Triggers real-time eligibility re-check against the Supplier Master Service.

**Endpoint:** `POST /events/{event_id}/bids`  
**Role(s):** `supplier`

**Request Body:**

```json
{
  "bid_amount": 480000.00,
  "currency": "USD",
  "technical_proposal_url": "https://storage.example.com/proposals/abc123.pdf",
  "notes": "Includes 24/7 support and training for 100 users"
}
```

**Response:** `201 Created`

```json
{
  "bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "bid_amount": 480000.00,
  "currency": "USD",
  "eligibility_snapshot": {
    "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "is_eligible": true,
    "status": "APPROVED",
    "blocking_reasons": [],
    "categories": ["SOFTWARE_LICENSES"],
    "checked_at": "2026-06-05T10:00:00Z"
  },
  "submitted_at": "2026-06-05T10:00:00Z"
}
```

**Validation Rules:**

- Event status must be `BIDDING_OPEN`
- Supplier must have an `ACCEPTED` invitation
- Currency must match event currency
- Bid amount must be positive
- Supplier must pass real-time eligibility check

**Error Cases:**

- `422 Unprocessable Entity` with `BIDDING_WINDOW_CLOSED` if event is not in `BIDDING_OPEN` status
- `422 Unprocessable Entity` with `NO_INVITATION` if supplier not invited
- `422 Unprocessable Entity` with `SUPPLIER_NOT_ELIGIBLE` if eligibility check fails
- `503 Service Unavailable` with `ELIGIBILITY_CHECK_UNAVAILABLE` if Supplier Master Service is unreachable

---

### List Event Bids

Retrieve all bids for a specific event.

**Endpoint:** `GET /events/{event_id}/bids`  
**Role(s):** `buyer`, `admin`

**Query Parameters:**

| Parameter | Type | Required | Description |
|---|---|---|---|
| `include_withdrawn` | boolean | No | Include withdrawn bids (default: false) |

**Response:** `200 OK`

```json
{
  "bids": [
    {
      "bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
      "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "bid_amount": 480000.00,
      "currency": "USD",
      "is_withdrawn": false,
      "submitted_at": "2026-06-05T10:00:00Z",
      "updated_at": "2026-06-05T10:00:00Z"
    }
  ]
}
```

---

### Get Bid Details

Retrieve a specific bid.

**Endpoint:** `GET /events/{event_id}/bids/{bid_id}`  
**Role(s):** `buyer`, `admin`, `supplier` (suppliers can only see their own bids)

**Response:** `200 OK`

```json
{
  "bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "invitation_id": "9b7d8c3a-1234-5678-9abc-def012345678",
  "bid_amount": 480000.00,
  "currency": "USD",
  "technical_proposal_url": "https://storage.example.com/proposals/abc123.pdf",
  "notes": "Includes 24/7 support and training for 100 users",
  "is_withdrawn": false,
  "eligibility_snapshot": {
    "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "is_eligible": true,
    "status": "APPROVED",
    "blocking_reasons": [],
    "categories": ["SOFTWARE_LICENSES"],
    "checked_at": "2026-06-05T10:00:00Z"
  },
  "submitted_at": "2026-06-05T10:00:00Z",
  "updated_at": "2026-06-05T10:00:00Z"
}
```

---

### Update Bid

Update bid amount or notes. Only allowed while event is in `BIDDING_OPEN` status.

**Endpoint:** `PATCH /events/{event_id}/bids/{bid_id}`  
**Role(s):** `supplier`

**Request Body:**

```json
{
  "bid_amount": 470000.00,
  "notes": "Revised bid with extended support period"
}
```

**Response:** `200 OK`

```json
{
  "bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "bid_amount": 470000.00,
  "updated_at": "2026-06-07T14:00:00Z"
}
```

**Authorization:**

- Suppliers can only update their own bids

---

### Withdraw Bid

Soft-delete a bid (sets `is_withdrawn = true`).

**Endpoint:** `DELETE /events/{event_id}/bids/{bid_id}`  
**Role(s):** `supplier`

**Response:** `204 No Content`

**Authorization:**

- Suppliers can only withdraw their own bids

---

## Award Decision

### Award Event

Award the event to a winning supplier. Transitions event status to `AWARDED`.

**Endpoint:** `POST /events/{event_id}/award`  
**Role(s):** `buyer`

**Request Body:**

```json
{
  "winning_bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "award_rationale": "Best value considering price and technical proposal"
}
```

**Response:** `201 Created`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "awarded_to_supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "winning_bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "awarded_at": "2026-06-16T10:00:00Z",
  "award_rationale": "Best value considering price and technical proposal"
}
```

**Validation Rules:**

- Event status must be `BIDDING_CLOSED`
- The specified `winning_bid_id` must be a valid, non-withdrawn bid for this event

**Error Cases:**

- `422 Unprocessable Entity` with `NO_BIDS_AVAILABLE` if event has no bids

---

### Get Award Details

Retrieve award details and rationale.

**Endpoint:** `GET /events/{event_id}/award`  
**Role(s):** `buyer`, `admin`

**Response:** `200 OK`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "awarded_to_supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "winning_bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "awarded_at": "2026-06-16T10:00:00Z",
  "award_rationale": "Best value considering price and technical proposal"
}
```

---

## Audit Trail

### Get Event Audit Log

Retrieve the full audit trail for a specific event.

**Endpoint:** `GET /events/{event_id}/audit`  
**Role(s):** `admin`, `buyer`

**Response:** `200 OK`

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "audit_entries": [
    {
      "log_id": "abc123...",
      "action": "EVENT_CREATED",
      "actor_id": "jane.smith@company.com",
      "actor_role": "buyer",
      "payload": {
        "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
        "title": "Enterprise Software Licenses"
      },
      "performed_at": "2026-05-13T10:00:00Z",
      "correlation_id": "corr-001"
    },
    {
      "log_id": "def456...",
      "action": "SUPPLIER_INVITED",
      "actor_id": "jane.smith@company.com",
      "actor_role": "buyer",
      "payload": {
        "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
        "invitation_id": "9b7d8c3a-1234-5678-9abc-def012345678"
      },
      "performed_at": "2026-05-13T12:00:00Z",
      "correlation_id": "corr-002"
    }
  ]
}
```

---

## Health Endpoints

### Liveness Probe

Check if the service process is running.

**Endpoint:** `GET /health/live`  
**Authentication:** None

**Response:** `200 OK`

```json
{
  "status": "alive",
  "timestamp": "2026-05-13T10:00:00Z"
}
```

---

### Readiness Probe

Check if the service is ready to accept traffic (database connected, upstream dependencies reachable).

**Endpoint:** `GET /health/ready`  
**Authentication:** None

**Response:** `200 OK`

```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "supplier_master_service": "ok"
  },
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Readiness Check Details:**

- **database:** Verifies connection to `sourcing_db` schema
- **supplier_master_service:** Pings the Supplier Master Service `/health/live` endpoint

If any check fails, the service returns `503 Service Unavailable`.

---

## Error Response Format

All error responses follow a consistent format:

```json
{
  "error": {
    "code": "SUPPLIER_NOT_ELIGIBLE",
    "message": "Supplier does not meet eligibility requirements for this event.",
    "details": [
      {
        "field": "status",
        "reason": "SUPPLIER_NOT_APPROVED"
      },
      {
        "field": "documents",
        "reason": "EXPIRED_COMPLIANCE_DOCUMENT",
        "document_type": "INSURANCE"
      }
    ],
    "correlation_id": "abc123xyz",
    "timestamp": "2026-05-05T14:00:00Z"
  }
}
```

### HTTP Status Codes

| Status | Usage |
|---|---|
| `200 OK` | Successful GET or PATCH |
| `201 Created` | Successful POST (resource created) |
| `204 No Content` | Successful DELETE |
| `400 Bad Request` | Malformed request body or missing required fields |
| `401 Unauthorized` | Missing or invalid JWT |
| `403 Forbidden` | Valid token but insufficient role or scope |
| `404 Not Found` | Resource does not exist |
| `409 Conflict` | Duplicate record (e.g., duplicate invitation) |
| `422 Unprocessable Entity` | Business rule violation (e.g., ineligible supplier, invalid state transition) |
| `429 Too Many Requests` | Rate limit exceeded |
| `503 Service Unavailable` | Downstream dependency (Supplier Master Service) unreachable |

### Common Error Codes

| Error Code | HTTP Status | Description |
|---|---|---|
| `SUPPLIER_NOT_ELIGIBLE` | 422 | Supplier failed eligibility check |
| `ELIGIBILITY_CHECK_UNAVAILABLE` | 503 | Supplier Master Service unreachable |
| `SUPPLIER_NOT_FOUND` | 422 | Supplier ID does not exist |
| `INVALID_STATE_TRANSITION` | 422 | Attempted event status transition not allowed |
| `BIDDING_WINDOW_CLOSED` | 422 | Bid submitted after deadline |
| `NO_INVITATION` | 422 | Supplier not invited to event |
| `DUPLICATE_INVITATION` | 409 | Supplier already invited to event |
| `NO_BIDS_AVAILABLE` | 422 | Attempted to award event with no bids |
| `CATEGORY_MISMATCH` | 422 | Supplier category does not match event category |

---

*End of API Endpoints Document*
