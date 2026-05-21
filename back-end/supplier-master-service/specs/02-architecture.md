# Supplier Master Service — Architecture

> **Service:** Supplier Master Service (Service A)  
> **Technology Stack:** Node.js  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [System Architecture Overview](#system-architecture-overview)
2. [Service Architecture](#service-architecture)
3. [Inter-Service Communication](#inter-service-communication)
4. [Eligibility Check Implementation](#eligibility-check-implementation)
5. [Service-to-Service Authentication](#service-to-service-authentication)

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
| **Application Framework** | Node.js (LTS) with Express.js | Mature, high-performance web framework with rich middleware ecosystem |
| **Database** | SQL Server Express | Relational database for supplier data (`supplier_db` schema) |
| **Authentication** | JWT validation | Stateless token-based authentication with role claims |
| **API Documentation** | OpenAPI 3.0 / Swagger UI | Auto-generated at `/docs` and `/openapi.json` |
| **Encryption** | Node.js crypto module | AES-256 encryption for banking data |
| **Observability** | OpenTelemetry + Prometheus | Structured logging, metrics, distributed tracing |

### Key Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| **Communication style** | Synchronous REST (inbound) | Sourcing Event Service calls eligibility endpoint in real time |
| **Database isolation** | Separate `supplier_db` schema | Service autonomy; no cross-schema joins |
| **Auth strategy** | JWT with role claims | Stateless, portable across services |
| **API documentation** | OpenAPI/Swagger auto-published | Self-service for consuming teams |
| **Language** | Node.js | Per business requirement; excellent npm ecosystem for middleware |

---

## Inter-Service Communication

### Communication Pattern

The Supplier Master Service is **called by** the Sourcing Event Service at two critical gates:

| Gate | Trigger | Endpoint on Supplier Master Service |
|---|---|---|
| **Invitation Gate** | Buyer attempts to invite a supplier to an event | `GET /api/v1/suppliers/{supplier_id}/eligibility` |
| **Bid Submission Gate** | Supplier attempts to submit a bid | `GET /api/v1/suppliers/{supplier_id}/eligibility` |

### Inbound Requests from Sourcing Event Service

The Supplier Master Service receives **synchronous HTTP REST** requests from the Sourcing Event Service to validate supplier eligibility.

**Request Example:**

```http
GET /api/v1/suppliers/3fa85f64-5717-4562-b3fc-2c963f66afa6/eligibility HTTP/1.1
Host: supplier-master-service.internal
Authorization: Bearer <jwt_token>
X-Internal-Api-Key: <secret>
X-Correlation-ID: <correlation_id>
```

**Success Response (200 OK):**

```json
{
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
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
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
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

---

## Eligibility Check Implementation

### Eligibility Logic

The `/eligibility` endpoint evaluates the following criteria:

```javascript
// Pseudo-code for eligibility check
async function checkEligibility(supplierId) {
  const supplier = await db.suppliers.findById(supplierId);
  
  if (!supplier) {
    throw new NotFoundError("Supplier not found");
  }
  
  const blockingReasons = [];
  
  // 1. Check supplier status
  if (supplier.status !== "APPROVED") {
    blockingReasons.push("SUPPLIER_NOT_APPROVED");
  }
  
  // 2. Check if suspended
  if (supplier.status === "SUSPENDED") {
    blockingReasons.push("SUSPENDED");
  }
  
  // 3. Check compliance documents
  const docs = await db.complianceDocuments.findBySupplier(supplierId);
  const unverifiedDocs = docs.filter(d => !d.is_verified);
  const expiredDocs = docs.filter(d => d.expiry_date && d.expiry_date < new Date());
  
  if (unverifiedDocs.length > 0) {
    blockingReasons.push("UNVERIFIED_COMPLIANCE_DOCUMENT");
  }
  
  if (expiredDocs.length > 0) {
    blockingReasons.push("EXPIRED_COMPLIANCE_DOCUMENT");
  }
  
  // 4. Check banking information
  const banking = await db.bankingInfo.findBySupplier(supplierId);
  if (!banking) {
    blockingReasons.push("MISSING_BANKING_INFO");
  }
  
  // 5. Get categories
  const categories = await db.supplierCategories.findBySupplier(supplierId);
  
  return {
    supplier_id: supplierId,
    is_eligible: blockingReasons.length === 0,
    status: supplier.status,
    blocking_reasons: blockingReasons,
    categories: categories.map(c => c.category_code),
    checked_at: new Date().toISOString()
  };
}
```

### Eligibility Criteria Summary

| Criterion | Check | Blocking Reason if Failed |
|---|---|---|
| Supplier exists | Database lookup | `SUPPLIER_NOT_FOUND` (404 response) |
| Status is `APPROVED` | `supplier.status === 'APPROVED'` | `SUPPLIER_NOT_APPROVED` |
| Not suspended | `supplier.status !== 'SUSPENDED'` | `SUSPENDED` |
| Documents verified | All docs have `is_verified = true` | `UNVERIFIED_COMPLIANCE_DOCUMENT` |
| Documents not expired | All docs have `expiry_date` null or future | `EXPIRED_COMPLIANCE_DOCUMENT` |
| Banking info exists | `supplier_banking_info` record exists | `MISSING_BANKING_INFO` |

### Performance Optimization

- **Single Query:** All eligibility checks consolidated into a single database transaction
- **Caching (Future):** Consider caching eligibility responses for 30-60 seconds with cache invalidation on status change
- **Indexing:** Database indexes on `supplier_id`, `status`, `is_verified`, `expiry_date` for fast lookups

---

## Service-to-Service Authentication

### Dual Authentication Gate

The `/eligibility` endpoint enforces **dual authentication**:

1. **JWT Token:** Standard bearer token with role claims
2. **Internal API Key:** Secret key shared only with the Sourcing Event Service

**Validation Logic:**

```javascript
// Pseudo-code for dual authentication
function authenticateEligibilityRequest(req) {
  // Gate 1: JWT validation
  const token = extractBearerToken(req.headers.authorization);
  const claims = validateJWT(token); // Throws 401 if invalid
  
  // Gate 2: Internal API key validation
  const apiKey = req.headers['x-internal-api-key'];
  if (apiKey !== process.env.INTERNAL_API_KEY) {
    throw new ForbiddenError("Invalid internal API key");
  }
  
  return claims;
}
```

### Internal API Key Management

| Property | Value |
|---|---|
| **Storage** | Environment variable: `INTERNAL_API_KEY` |
| **Format** | 64-character random alphanumeric string |
| **Rotation** | Quarterly via secrets management platform |
| **Validation** | Constant-time comparison to prevent timing attacks |
| **Distribution** | Shared only with Sourcing Event Service via secure channel |

**Security Requirements:**

- ❌ Never hardcoded in source code or config files
- ✅ Stored in environment variables or secrets vault (e.g., Azure Key Vault, HashiCorp Vault)
- ✅ Rotated regularly (every 90 days)
- ✅ Different keys for `dev`, `staging`, and `production` environments

---

## Communication Flows

### Sequence: Eligibility Check from Sourcing Event Service

```
Sourcing Event Service    Supplier Master Service    Database (supplier_db)
         │                         │                         │
         │ GET /suppliers/{id}     │                         │
         │ /eligibility            │                         │
         │ (JWT + Internal API Key)│                         │
         │────────────────────────►│                         │
         │                         │ Validate JWT + API Key  │
         │                         │                         │
         │                         │ Query supplier status,  │
         │                         │ docs, banking           │
         │                         │────────────────────────►│
         │                         │◄────────────────────────│
         │                         │                         │
         │                         │ Evaluate eligibility    │
         │                         │ criteria                │
         │                         │                         │
         │◄────────────────────────│                         │
         │  {is_eligible: true}    │                         │
```

### Correlation ID Propagation

Every eligibility check request includes an `X-Correlation-ID` header:

- **Purpose:** Enable distributed tracing across both services
- **Format:** UUID v4
- **Propagation:** Logged in all database queries, audit log entries, and structured logs
- **Usage:** Search logs by correlation ID to trace a single bid submission end-to-end

---

*End of Architecture Document*
