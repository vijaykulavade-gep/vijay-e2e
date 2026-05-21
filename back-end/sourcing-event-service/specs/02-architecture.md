# Sourcing Event Service — Architecture

> **Service:** Sourcing Event Service (Service B)  
> **Technology Stack:** Python / FastAPI  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [System Architecture Overview](#system-architecture-overview)
2. [Service Architecture](#service-architecture)
3. [Inter-Service Communication](#inter-service-communication)
4. [Communication Flows](#communication-flows)
5. [Resilience Strategy](#resilience-strategy)

---

## System Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                         CLIENT LAYER                                │
│                                                                     │
│   ┌─────────────────────────┐    ┌─────────────────────────────┐   │
│   │   Internal Buyer Portal  │    │  External Supplier Portal   │   │
│   │  (Category Manager,      │    │  (Supplier Admin)           │   │
│   │   Compliance Officer,    │    │                             │   │
│   │   Platform SRE)          │    │                             │   │
│   └────────────┬────────────┘    └──────────────┬──────────────┘   │
└────────────────│──────────────────────────────────│─────────────────┘
                 │                                  │
                 ▼                                  ▼
┌────────────────────────────────────────────────────────────────────┐
│                        API GATEWAY / LOAD BALANCER                 │
│            (JWT validation, rate limiting, CORS enforcement)       │
└────────────┬───────────────────────────────────────┬───────────────┘
             │                                       │
             ▼                                       ▼
┌────────────────────────┐             ┌──────────────────────────────┐
│  Service A             │◄────────────│  Service B                   │
│  Supplier Master       │  REST call  │  Sourcing Event Service      │
│  Service (Node.js)     │  (sync)     │  (Python / FastAPI)          │
│                        │             │                              │
│  • Supplier lifecycle  │             │  • Event creation & mgmt     │
│  • Verification status │             │  • Supplier invitations      │
│  • Compliance flags    │             │  • Bid submission            │
│  • Category mapping    │             │  • Award decisions           │
│  • /eligibility check  │             │                              │
└──────────┬─────────────┘             └──────────────┬───────────────┘
           │                                          │
           ▼                                          ▼
┌──────────────────────┐              ┌───────────────────────────────┐
│  SQL Server Express  │              │  SQL Server Express           │
│  Schema: supplier_db │              │  Schema: sourcing_db          │
└──────────────────────┘              └───────────────────────────────┘
           │                                          │
           └──────────────────┬───────────────────────┘
                              ▼
              ┌───────────────────────────┐
              │   Observability Stack     │
              │  (Structured Logs,        │
              │   Metrics, Distributed    │
              │   Traces — Correlation ID │
              │   shared across services) │
              └───────────────────────────┘
```

---

## Service Architecture

### Technology Stack

| Component | Technology | Purpose |
|---|---|---|
| **Application Framework** | Python 3.11+ / FastAPI | High-performance async web framework with automatic OpenAPI generation |
| **Database** | SQL Server Express | Relational database for sourcing event data (`sourcing_db` schema) |
| **Authentication** | JWT validation | Stateless token-based authentication with role claims |
| **API Documentation** | OpenAPI 3.0 / Swagger UI | Auto-generated at `/docs` and `/openapi.json` |
| **HTTP Client** | httpx / requests | Synchronous REST calls to Supplier Master Service |
| **Observability** | OpenTelemetry + Prometheus | Structured logging, metrics, distributed tracing |

### Key Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| **Communication style** | Synchronous REST | Real-time eligibility validation required before state changes |
| **Database isolation** | Separate `sourcing_db` schema | Service autonomy; no cross-schema joins |
| **Auth strategy** | JWT with role claims | Stateless, portable across services |
| **API documentation** | OpenAPI/Swagger auto-published | Self-service for consuming teams |
| **Language** | Python / FastAPI | Per business requirement; excellent async support for I/O-bound operations |

---

## Inter-Service Communication

### Communication Pattern

The Sourcing Event Service calls the **Supplier Master Service** **synchronously over HTTP REST** at two critical gates:

| Gate | Trigger | Endpoint Called on Supplier Master Service |
|---|---|---|
| **Invitation Gate** | Buyer attempts to invite a supplier to an event | `GET /api/v1/suppliers/{supplier_id}/eligibility` |
| **Bid Submission Gate** | Supplier attempts to submit a bid | `GET /api/v1/suppliers/{supplier_id}/eligibility` |

### Service-to-Service Authentication

- **Internal API Key:** The Sourcing Event Service sends requests to the Supplier Master Service using a **dedicated internal API key** passed as a request header: `X-Internal-Api-Key: <secret>`
- **Dual Authentication:** The Supplier Master Service validates both the internal API key and JWT claims on the `/eligibility` endpoint
- **Secret Management:** The internal API key is stored as an environment variable (never hardcoded) and rotated via secrets management

### Eligibility Check Contract

**Request:**
```http
GET /api/v1/suppliers/{supplier_id}/eligibility
Headers:
  Authorization: Bearer <jwt_token>
  X-Internal-Api-Key: <secret>
  X-Correlation-ID: <correlation_id>
```

**Success Response (200 OK):**
```json
{
  "supplier_id": "uuid",
  "is_eligible": true,
  "status": "APPROVED",
  "blocking_reasons": [],
  "categories": ["IT_HARDWARE", "SOFTWARE_LICENSES"],
  "checked_at": "2026-05-05T14:00:00Z"
}
```

**Ineligible Response (200 OK):**
```json
{
  "supplier_id": "uuid",
  "is_eligible": false,
  "status": "UNDER_REVIEW",
  "blocking_reasons": [
    "SUPPLIER_NOT_APPROVED",
    "EXPIRED_COMPLIANCE_DOCUMENT"
  ],
  "categories": [],
  "checked_at": "2026-05-05T14:00:00Z"
}
```

### Possible Blocking Reasons

| Blocking Reason | Description |
|---|---|
| `SUPPLIER_NOT_APPROVED` | Status is not `APPROVED` |
| `EXPIRED_COMPLIANCE_DOCUMENT` | One or more documents past expiry date |
| `UNVERIFIED_COMPLIANCE_DOCUMENT` | Required docs not yet verified |
| `MISSING_BANKING_INFO` | No banking record on file |
| `SUSPENDED` | Explicitly suspended by compliance officer |

---

## Communication Flows

### Sequence: Supplier Invitation Flow

```
Category Manager        Service B              Service A             Database (sourcing_db)
      │                     │                      │                       │
      │ POST /events/{id}    │                      │                       │
      │ /invitations         │                      │                       │
      │─────────────────────►│                      │                       │
      │                      │ GET /suppliers/      │                       │
      │                      │ {id}/eligibility     │                       │
      │                      │─────────────────────►│                       │
      │                      │                      │ Check status,         │
      │                      │                      │ docs, banking         │
      │                      │                      │◄──────────────────────│
      │                      │◄─────────────────────│                       │
      │                      │  {is_eligible: true} │                       │
      │                      │                      │                       │
      │                      │ Snapshot eligibility │                       │
      │                      │ response + insert    │                       │
      │                      │ invitation record    │                       │
      │                      │──────────────────────────────────────────────►│
      │◄─────────────────────│                      │                       │
      │  201 Created         │                      │                       │
```

**Flow Steps:**

1. Category Manager sends POST request to create invitation
2. Sourcing Event Service calls Supplier Master Service eligibility endpoint
3. Supplier Master Service validates supplier status, compliance docs, and banking info
4. If eligible, Sourcing Event Service snapshots the eligibility response
5. Invitation record inserted into `event_invitations` table with eligibility snapshot
6. 201 Created response returned to Category Manager

### Sequence: Bid Submission Flow

```
Supplier Admin          Service B              Service A             Database (sourcing_db)
      │                     │                      │                       │
      │ POST /events/{id}    │                      │                       │
      │ /bids                │                      │                       │
      │─────────────────────►│                      │                       │
      │                      │ Verify invitation    │                       │
      │                      │ status = ACCEPTED    │                       │
      │                      │──────────────────────────────────────────────►│
      │                      │                      │                       │
      │                      │ GET /suppliers/      │                       │
      │                      │ {id}/eligibility     │                       │
      │                      │─────────────────────►│                       │
      │                      │◄─────────────────────│                       │
      │                      │ {is_eligible: true}  │                       │
      │                      │                      │                       │
      │                      │ Insert bid record    │                       │
      │                      │ with snapshot        │                       │
      │                      │──────────────────────────────────────────────►│
      │◄─────────────────────│                      │                       │
      │  201 Created         │                      │                       │
```

**Flow Steps:**

1. Supplier Admin submits bid for an event
2. Sourcing Event Service verifies the supplier has an `ACCEPTED` invitation
3. Sourcing Event Service calls Supplier Master Service eligibility endpoint (real-time re-check)
4. If still eligible, eligibility response is snapshotted
5. Bid record inserted into `bids` table with eligibility snapshot
6. 201 Created response returned to Supplier Admin

> **Design Note:** Eligibility snapshots at both invitation and bid submission time ensure the audit trail reflects the supplier's compliance state at each critical gate, not just the current state.

---

## Resilience Strategy

### Error Handling for Supplier Master Service Calls

| Scenario | Behavior |
|---|---|
| **Service A is unreachable (timeout)** | Service B returns `503 Service Unavailable` with `ELIGIBILITY_CHECK_UNAVAILABLE` error code. Invitation/bid is **not** created. |
| **Service A returns `404` for supplier** | Service B returns `422 Unprocessable Entity` with `SUPPLIER_NOT_FOUND` error code |
| **Service A returns `is_eligible: false`** | Service B returns `422 Unprocessable Entity` with blocking reasons forwarded to caller |
| **Service A responds slowly** | Timeout of **3 seconds** enforced on eligibility call; treated as unavailable if exceeded |
| **Service A returns unexpected response schema** | Service B treats as `ELIGIBILITY_CHECK_UNAVAILABLE`, logs full response payload, returns `503` |

### Timeout Configuration

```python
ELIGIBILITY_CHECK_TIMEOUT = 3.0  # seconds
ELIGIBILITY_CHECK_RETRY_COUNT = 1  # Single retry on timeout
```

### Circuit Breaker (Future Enhancement)

Consider implementing a circuit breaker pattern if the Supplier Master Service experiences degraded performance:

- **Open threshold:** 50% failure rate over 10 requests
- **Half-open retry:** After 30 seconds, allow 1 test request
- **Closed recovery:** 3 consecutive successes closes the circuit

### Correlation ID Propagation

Every request to the Supplier Master Service includes an `X-Correlation-ID` header to enable distributed tracing across services:

```python
headers = {
    "Authorization": f"Bearer {jwt_token}",
    "X-Internal-Api-Key": internal_api_key,
    "X-Correlation-ID": correlation_id
}
```

---

*End of Architecture Document*
