# Supplier Master Service — Security

> **Service:** Supplier Master Service (Service A)  
> **Technology Stack:** Node.js  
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

The Supplier Master Service uses **JSON Web Tokens (JWT)** for stateless authentication. All API endpoints (except `/health/*`) require a valid JWT passed in the `Authorization` header:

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
  "roles": ["admin"],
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
| `roles` | array | List of role claims (e.g., `["admin"]`, `["supplier"]`, `["buyer"]`) |
| `supplier_id` | string (UUID) or null | Populated for `supplier` role tokens; scopes data access to that supplier |
| `iat` | integer | Issued at timestamp (Unix epoch) |
| `exp` | integer | Expiration timestamp (Unix epoch) |
| `iss` | string | Token issuer (identity provider URL) |

### Role-Specific Token Behavior

#### Admin Token Example

```json
{
  "sub": "a1b2c3d4-5678-90ab-cdef-1234567890ab",
  "name": "Compliance Officer",
  "email": "compliance@company.com",
  "roles": ["admin"],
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

> **Note:** For `supplier` role tokens, the `supplier_id` claim is mandatory and used to scope all data access. Suppliers can only view and update their own profile and documents.

---

## Authorization Rules

### Role-Based Access Control (RBAC)

Each endpoint enforces role-based authorization after JWT validation:

| Endpoint Category | Allowed Roles | Additional Constraints |
|---|---|---|
| **Register Supplier** | `admin`, `supplier` | None |
| **View All Suppliers** | `admin`, `buyer` | None |
| **View Specific Supplier** | `admin`, `buyer`, `supplier` | Suppliers can only view their own profile |
| **Update Supplier Profile** | `admin`, `supplier` | Suppliers can only update their own profile |
| **Transition Supplier Status** | `admin` | None |
| **Upload Documents** | `supplier` | Must match `supplier_id` in profile |
| **Verify Documents** | `admin` | None |
| **View Documents** | `admin`, `buyer` | None |
| **Add Categories** | `admin`, `supplier` | Suppliers can only add to their own profile |
| **Remove Categories** | `admin` | None |
| **Eligibility Check** | Service-to-service (internal API key + JWT) | Dual authentication required |

### Supplier Data Scoping

For tokens with the `supplier` role:

- **Scoping Rule:** The `supplier_id` claim in the JWT **must** match the `supplier_id` in the resource being accessed
- **Enforcement:** All supplier-scoped endpoints validate `supplier_id` from JWT against resource ownership
- **403 Forbidden Response:** Returned if a supplier attempts to access another supplier's data

**Example Enforcement:**

```javascript
// Pseudo-code for supplier authorization check
function authorizeSupplier(jwtSupplierId, resourceSupplierId) {
  if (jwtSupplierId !== resourceSupplierId) {
    throw new ForbiddenError("UNAUTHORIZED_ACCESS");
  }
}
```

---

## Service-to-Service Authentication

### Internal API Key for Eligibility Endpoint

The `/eligibility` endpoint enforces **dual authentication** to ensure it's only called by the Sourcing Event Service:

1. **JWT Token:** Standard bearer token with role claims
2. **Internal API Key:** Secret key passed as `X-Internal-Api-Key` header

**Validation Logic:**

```javascript
// Pseudo-code for dual authentication
function authenticateEligibilityRequest(req) {
  // Gate 1: JWT validation
  const token = extractBearerToken(req.headers.authorization);
  const claims = validateJWT(token); // Throws 401 if invalid
  
  // Gate 2: Internal API key validation
  const apiKey = req.headers['x-internal-api-key'];
  
  // Constant-time comparison to prevent timing attacks
  if (!crypto.timingSafeEqual(
    Buffer.from(apiKey || ''),
    Buffer.from(process.env.INTERNAL_API_KEY || '')
  )) {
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

## Rate Limiting

### Per-Role Rate Limits

| Endpoint Category | Role | Limit | Window |
|---|---|---|---|
| **Supplier Registration** | Public / `supplier` | 10 requests | per minute per IP |
| **Document Upload** | `supplier` | 20 requests | per minute per supplier |
| **General API Endpoints** | `admin`, `buyer` | 100 requests | per minute per token |
| **Eligibility Check** | Service-to-service | 500 requests | per minute (shared pool) |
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
Access-Control-Allow-Origin: https://suppliers.procurement.com
Access-Control-Allow-Methods: GET, POST, PATCH
Access-Control-Allow-Headers: Authorization, Content-Type, X-Correlation-ID
Access-Control-Max-Age: 86400
```

### Preflight Requests

The service responds to `OPTIONS` preflight requests with appropriate CORS headers:

```http
OPTIONS /api/v1/suppliers HTTP/1.1
Origin: https://suppliers.procurement.com

Response:
HTTP/1.1 204 No Content
Access-Control-Allow-Origin: https://suppliers.procurement.com
Access-Control-Allow-Methods: GET, POST, PATCH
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

#### Banking Information Encryption

Banking account and routing numbers are **AES-256 encrypted** at rest:

**Encryption Implementation:**

```javascript
// Node.js encryption example
const crypto = require('crypto');
const algorithm = 'aes-256-cbc';
const key = Buffer.from(process.env.BANKING_ENCRYPTION_KEY, 'hex'); // 32 bytes
const iv = crypto.randomBytes(16);

function encrypt(text) {
  const cipher = crypto.createCipheriv(algorithm, key, iv);
  let encrypted = cipher.update(text, 'utf8', 'hex');
  encrypted += cipher.final('hex');
  return `${iv.toString('hex')}:${encrypted}`; // Store IV with encrypted data
}

function decrypt(encryptedData) {
  const [ivHex, encryptedHex] = encryptedData.split(':');
  const iv = Buffer.from(ivHex, 'hex');
  const decipher = crypto.createDecipheriv(algorithm, key, iv);
  let decrypted = decipher.update(encryptedHex, 'hex', 'utf8');
  decrypted += decipher.final('utf8');
  return decrypted;
}
```

**Key Management:**

- **Key Storage:** Encryption key stored in Azure Key Vault or HashiCorp Vault
- **Key Rotation:** Keys rotated annually; old keys retained for decryption of existing records
- **Access Control:** Only `admin` role and payment processing systems can decrypt

#### Document URLs

- **Compliance documents** stored in secure object storage (Azure Blob / S3)
- URLs returned in API responses are **pre-signed with time-limited access** (15-minute TTL)
- Pre-signed URL generation uses HMAC signature to prevent tampering

**Example:**

```json
{
  "document_url": "https://storage.example.com/docs/tax-cert.pdf?signature=xyz&expires=1746451500"
}
```

#### Personally Identifiable Information (PII)

- **Email addresses** and **user names** are logged only in structured logs with field masking
- **No PII in plain text logs:** Email addresses masked as `j***@company.com`
- **Correlation IDs used for tracing:** No user identifiers in trace span names
- **Tax IDs masked:** Only last 4 digits visible in logs: `***-****6789`

### Logging Security

#### Prohibited in Logs

- ❌ JWT tokens (full or partial)
- ❌ API keys
- ❌ Banking account numbers (encrypted or decrypted)
- ❌ Full tax IDs (only last 4 digits allowed)
- ❌ Unmasked PII (full email addresses, phone numbers)

#### Allowed in Logs (Structured Format)

- ✅ Correlation IDs
- ✅ User IDs (UUIDs from `sub` claim)
- ✅ Supplier IDs
- ✅ Masked email addresses (`j***@company.com`)
- ✅ Masked tax IDs (`***-****6789`)
- ✅ HTTP status codes, request paths, latencies

**Example Structured Log:**

```json
{
  "timestamp": "2026-05-13T10:00:00Z",
  "level": "info",
  "service": "supplier-master-service",
  "correlation_id": "abc123xyz",
  "user_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "action": "DOCUMENT_UPLOADED",
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "document_type": "TAX_CERT",
  "duration_ms": 124
}
```

### Database Security

#### Connection Security

- **Encrypted Connections:** All database connections use TLS
- **Connection String:** Stored in environment variable with encrypted credentials
- **Principle of Least Privilege:** Service account has only necessary permissions (`SELECT`, `INSERT`, `UPDATE` on `supplier_db` schema)

#### Schema Isolation

- **No cross-schema access:** Supplier Master Service only accesses `supplier_db` schema
- **Sourcing event data:** Never accessed directly; communication via REST APIs only

#### SQL Injection Prevention

- **Parameterized Queries:** All database queries use parameterized statements (never string concatenation)
- **ORM Usage:** Use of ORM (e.g., Sequelize, TypeORM) with built-in SQL injection protection

**Example:**

```javascript
// ✅ Safe: parameterized query
const supplier = await db.query(
  'SELECT * FROM suppliers WHERE supplier_id = @supplierId',
  { supplierId }
);

// ❌ Unsafe: string concatenation (NEVER DO THIS)
const supplier = await db.query(
  `SELECT * FROM suppliers WHERE supplier_id = '${supplierId}'`
);
```

---

*End of Security Document*
