# Sourcing Event Service — Security

> **Service:** Sourcing Event Service (Service B)  
> **Technology Stack:** Python / FastAPI  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [Authentication & Authorization](#authentication--authorization)
2. [JWT Token Structure](#jwt-token-structure)
3. [Authorization Rules](#authorization-rules)
4. [Service-to-Service Authentication](#service-to-service-authentication)
5. [Rate Limiting](#rate-limiting)
6. [CORS Policy](#cors-policy)
7. [Data Security](#data-security)

---

## Authentication & Authorization

### JWT-Based Authentication

The Sourcing Event Service uses **JSON Web Tokens (JWT)** for stateless authentication. All API endpoints (except `/health/*`) require a valid JWT passed in the `Authorization` header:

```http
Authorization: Bearer <jwt_token>
```

### Token Validation

Every incoming request undergoes the following validation gates:

1. **Token Presence:** Verify `Authorization` header exists
2. **Token Signature:** Validate JWT signature using shared public key
3. **Token Expiry:** Check `exp` claim is not in the past
4. **Issuer Validation:** Verify `iss` claim matches expected issuer (`https://auth.procurement.internal`)
5. **Role Validation:** Extract `roles` claim and verify user has required role for the endpoint

### Response Codes

| Validation Failure | HTTP Status | Error Code |
|---|---|---|
| Missing `Authorization` header | `401 Unauthorized` | `MISSING_TOKEN` |
| Invalid signature | `401 Unauthorized` | `INVALID_TOKEN` |
| Expired token | `401 Unauthorized` | `TOKEN_EXPIRED` |
| Insufficient role | `403 Forbidden` | `INSUFFICIENT_PRIVILEGES` |

---

## JWT Token Structure

### Standard Claims

```json
{
  "sub": "user-uuid",
  "name": "Jane Smith",
  "email": "jane.smith@company.com",
  "roles": ["buyer"],
  "supplier_id": null,
  "iat": 1746450000,
  "exp": 1746453600,
  "iss": "https://auth.procurement.internal"
}
```

### Claim Definitions

| Claim | Type | Description |
|---|---|---|
| `sub` | string | Unique user identifier |
| `name` | string | Full name of the user |
| `email` | string | User email address |
| `roles` | array | List of role claims (e.g., `["buyer"]`, `["supplier"]`, `["admin"]`) |
| `supplier_id` | string (UUID) or null | Populated for `supplier` role tokens; scopes data access to that supplier |
| `iat` | integer | Issued at timestamp (Unix epoch) |
| `exp` | integer | Expiration timestamp (Unix epoch) |
| `iss` | string | Token issuer (identity provider URL) |

### Role-Specific Token Behavior

#### Buyer Token Example

```json
{
  "sub": "b4c7d3e8-1234-5678-90ab-cdef12345678",
  "name": "Jane Smith",
  "email": "jane.smith@company.com",
  "roles": ["buyer"],
  "supplier_id": null,
  "iat": 1746450000,
  "exp": 1746453600,
  "iss": "https://auth.procurement.internal"
}
```

#### Supplier Token Example

```json
{
  "sub": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "name": "Acme Corp Procurement Lead",
  "email": "procurement@acme.com",
  "roles": ["supplier"],
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "iat": 1746450000,
  "exp": 1746453600,
  "iss": "https://auth.procurement.internal"
}
```

> **Note:** For `supplier` role tokens, the `supplier_id` claim is mandatory and used to scope all data access. Suppliers can only view events they are invited to and can only submit/update/withdraw their own bids.

---

## Authorization Rules

### Role-Based Access Control (RBAC)

Each endpoint enforces role-based authorization after JWT validation:

| Endpoint Category | Allowed Roles | Additional Constraints |
|---|---|---|
| **Create Events** | `buyer` | None |
| **View All Events** | `buyer`, `admin` | None |
| **View Specific Event** | `buyer`, `admin`, `supplier` | Suppliers can only view events they are invited to |
| **Update/Transition Event** | `buyer` | Must be event creator or have `admin` role |
| **Invite Suppliers** | `buyer` | None |
| **Accept/Decline Invitation** | `supplier` | Must match `supplier_id` in invitation |
| **Submit Bid** | `supplier` | Must have `ACCEPTED` invitation and match `supplier_id` |
| **View All Bids** | `buyer`, `admin` | None |
| **View Specific Bid** | `buyer`, `admin`, `supplier` | Suppliers can only view their own bids |
| **Update/Withdraw Bid** | `supplier` | Must own the bid |
| **Award Event** | `buyer` | Must be event creator or have `admin` role |
| **View Audit Log** | `buyer`, `admin` | None |

### Supplier Data Scoping

For tokens with the `supplier` role:

- **Scoping Rule:** The `supplier_id` claim in the JWT **must** match the `supplier_id` in the resource being accessed
- **Enforcement:** All supplier-scoped endpoints validate `supplier_id` from JWT against resource ownership
- **403 Forbidden Response:** Returned if a supplier attempts to access another supplier's data

**Example Enforcement:**

```python
# Pseudo-code for supplier authorization check
def authorize_supplier(jwt_supplier_id: str, resource_supplier_id: str):
    if jwt_supplier_id != resource_supplier_id:
        raise HTTPException(status_code=403, detail="INSUFFICIENT_PRIVILEGES")
```

---

## Service-to-Service Authentication

### Internal API Key

When the Sourcing Event Service calls the **Supplier Master Service** for eligibility checks, it uses **dual authentication**:

1. **JWT Token:** The same JWT token from the incoming request is forwarded
2. **Internal API Key:** A dedicated `X-Internal-Api-Key` header is added

**Request Example:**

```http
GET /api/v1/suppliers/{supplier_id}/eligibility HTTP/1.1
Host: supplier-master-service.internal
Authorization: Bearer <jwt_token>
X-Internal-Api-Key: <secret_api_key>
X-Correlation-ID: <correlation_id>
```

### Internal API Key Management

| Property | Value |
|---|---|
| **Storage** | Environment variable: `SUPPLIER_SERVICE_API_KEY` |
| **Format** | 64-character random alphanumeric string |
| **Rotation** | Quarterly via secrets management platform |
| **Validation** | Supplier Master Service validates key on `/eligibility` endpoint |

**Security Requirements:**

- ❌ Never hardcoded in source code or config files
- ✅ Stored in environment variables or secrets vault (e.g., Azure Key Vault, HashiCorp Vault)
- ✅ Rotated regularly (every 90 days)
- ✅ Different keys for `dev`, `staging`, and `production` environments

---

## Rate Limiting

### Per-Role Rate Limits

| Endpoint Category | Role | Limit | Window |
|---|---|---|---|
| **Bid Submission** | `supplier` | 20 requests | per minute per supplier |
| **General API Endpoints** | `buyer`, `admin` | 100 requests | per minute per token |
| **Invitation Creation** | `buyer` | 50 requests | per minute per token |
| **Health Endpoints** | None | No limit | — |

### Rate Limit Headers

Responses include rate limit information in headers:

```http
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 87
X-RateLimit-Reset: 1746450060
```

### Rate Limit Exceeded Response

**HTTP Status:** `429 Too Many Requests`

```json
{
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "You have exceeded the rate limit. Please try again later.",
    "retry_after": 42,
    "correlation_id": "abc123xyz",
    "timestamp": "2026-05-13T10:00:00Z"
  }
}
```

### Implementation Strategy

- **Token Bucket Algorithm:** Used for rate limiting
- **Storage:** In-memory cache (Redis recommended for production)
- **Key:** Rate limits keyed by `sub` claim from JWT (user identity)

---

## CORS Policy

### Allowed Origins

| Environment | Origin | Methods |
|---|---|---|
| **Internal Buyer Portal** | `https://buyer.procurement.internal` | GET, POST, PATCH, DELETE |
| **External Supplier Portal** | `https://suppliers.procurement.com` | GET, POST, PATCH |

### CORS Headers

```http
Access-Control-Allow-Origin: https://buyer.procurement.internal
Access-Control-Allow-Methods: GET, POST, PATCH, DELETE
Access-Control-Allow-Headers: Authorization, Content-Type, X-Correlation-ID
Access-Control-Max-Age: 86400
```

### Preflight Requests

The service responds to `OPTIONS` preflight requests with appropriate CORS headers:

```http
OPTIONS /api/v1/events HTTP/1.1
Origin: https://buyer.procurement.internal

Response:
HTTP/1.1 204 No Content
Access-Control-Allow-Origin: https://buyer.procurement.internal
Access-Control-Allow-Methods: GET, POST, PATCH, DELETE
Access-Control-Allow-Headers: Authorization, Content-Type, X-Correlation-ID
```

---

## Data Security

### Transport Layer Security (TLS)

- **TLS Version:** TLS 1.2+ (TLS 1.3 preferred)
- **Certificate Management:** Auto-renewed via Let's Encrypt or enterprise CA
- **HTTPS Only:** All API traffic over HTTPS; HTTP requests redirected to HTTPS
- **API Gateway:** TLS termination at API Gateway / Load Balancer

### Sensitive Data Handling

#### Document URLs

- **Compliance documents** and **technical proposals** are stored in secure object storage (Azure Blob / S3)
- URLs returned in API responses are **pre-signed with time-limited access** (15-minute TTL)
- Pre-signed URL generation uses HMAC signature to prevent tampering

**Example:**

```json
{
  "technical_proposal_url": "https://storage.example.com/proposals/abc123.pdf?signature=xyz&expires=1746451500"
}
```

#### Personally Identifiable Information (PII)

- **Email addresses** and **user names** are logged only in structured logs with field masking
- **No PII in plain text logs:** Email addresses masked as `j***@company.com`
- **Correlation IDs used for tracing:** No user identifiers in trace span names

### Logging Security

#### Prohibited in Logs

- ❌ JWT tokens (full or partial)
- ❌ API keys
- ❌ Bid amounts (unless explicitly required for audit)
- ❌ Unmasked PII (full email addresses, phone numbers)

#### Allowed in Logs (Structured Format)

- ✅ Correlation IDs
- ✅ User IDs (UUIDs from `sub` claim)
- ✅ Event IDs, bid IDs, invitation IDs
- ✅ Masked email addresses (`j***@company.com`)
- ✅ HTTP status codes, request paths, latencies

**Example Structured Log:**

```json
{
  "timestamp": "2026-05-13T10:00:00Z",
  "level": "info",
  "service": "sourcing-event-service",
  "correlation_id": "abc123xyz",
  "user_id": "b4c7d3e8-1234-5678-90ab-cdef12345678",
  "action": "BID_SUBMITTED",
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "duration_ms": 342
}
```

### Database Security

#### Connection Security

- **Encrypted Connections:** All database connections use TLS
- **Connection String:** Stored in environment variable with encrypted credentials
- **Principle of Least Privilege:** Service account has only necessary permissions (`SELECT`, `INSERT`, `UPDATE` on `sourcing_db` schema)

#### Schema Isolation

- **No cross-schema access:** Sourcing Event Service only accesses `sourcing_db` schema
- **Supplier data fetched via API:** Supplier Master Service data accessed via REST, not database joins

---

*End of Security Document*
