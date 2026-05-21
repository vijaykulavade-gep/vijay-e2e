# Supplier Master Service — API Endpoints

> **Service:** Supplier Master Service (Service A)  
> **Technology Stack:** Node.js  
> **Base URL:** `/api/v1`  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [API Overview](#api-overview)
2. [Supplier Registration & Management](#supplier-registration--management)
3. [Compliance Documents](#compliance-documents)
4. [Category Mappings](#category-mappings)
5. [Eligibility Check (Internal)](#eligibility-check-internal)
6. [Health Endpoints](#health-endpoints)
7. [Error Response Format](#error-response-format)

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

## Supplier Registration & Management

### Register New Supplier

Register a new supplier with company details and primary contact information.

**Endpoint:** `POST /suppliers`  
**Role(s):** `admin`, `supplier`

**Request Body:**

```json
{
  "legal_name": "Acme Corporation Ltd.",
  "trading_name": "Acme Corp",
  "tax_id": "12-3456789",
  "country_of_registration": "US",
  "primary_contact_email": "procurement@acme.com",
  "primary_contact_name": "John Doe",
  "website_url": "https://www.acme.com"
}
```

**Response:** `201 Created`

```json
{
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "legal_name": "Acme Corporation Ltd.",
  "status": "PENDING",
  "created_at": "2026-05-13T10:00:00Z"
}
```

**Error Cases:**

- `409 Conflict` with `DUPLICATE_TAX_ID` if `tax_id` already exists
- `409 Conflict` with `DUPLICATE_EMAIL` if `primary_contact_email` already exists

---

### List Suppliers

Retrieve a paginated list of suppliers. Supports filtering by status and category.

**Endpoint:** `GET /suppliers`  
**Role(s):** `admin`, `buyer`

**Query Parameters:**

| Parameter | Type | Required | Description |
|---|---|---|---|
| `status` | string | No | Filter by status (e.g., `PENDING`, `APPROVED`, `SUSPENDED`) |
| `category_code` | string | No | Filter by procurement category |
| `country` | string | No | Filter by country code (ISO 3166-1 alpha-2) |
| `page` | integer | No | Page number (default: 1) |
| `page_size` | integer | No | Items per page (default: 20, max: 100) |

**Response:** `200 OK`

```json
{
  "suppliers": [
    {
      "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
      "legal_name": "Acme Corporation Ltd.",
      "trading_name": "Acme Corp",
      "status": "APPROVED",
      "country_of_registration": "US",
      "primary_contact_email": "procurement@acme.com",
      "created_at": "2026-05-13T10:00:00Z"
    }
  ],
  "pagination": {
    "page": 1,
    "page_size": 20,
    "total_items": 156,
    "total_pages": 8
  }
}
```

---

### Get Supplier Profile

Retrieve full details of a specific supplier.

**Endpoint:** `GET /suppliers/{supplier_id}`  
**Role(s):** `admin`, `buyer`, `supplier` (suppliers can only view their own profile)

**Response:** `200 OK`

```json
{
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "legal_name": "Acme Corporation Ltd.",
  "trading_name": "Acme Corp",
  "tax_id": "12-3456789",
  "country_of_registration": "US",
  "status": "APPROVED",
  "primary_contact_email": "procurement@acme.com",
  "primary_contact_name": "John Doe",
  "website_url": "https://www.acme.com",
  "created_at": "2026-05-13T10:00:00Z",
  "updated_at": "2026-05-14T09:00:00Z",
  "created_by": "supplier@acme.com"
}
```

**Authorization:**

- Suppliers with `supplier` role can only view their own profile (matched by `supplier_id` claim in JWT)
- `admin` and `buyer` roles can view any supplier profile

---

### Update Supplier Profile

Update supplier profile fields (non-status fields only).

**Endpoint:** `PATCH /suppliers/{supplier_id}`  
**Role(s):** `admin`, `supplier` (suppliers can only update their own profile)

**Request Body (partial update):**

```json
{
  "trading_name": "Acme Corporation",
  "website_url": "https://www.acmecorp.com",
  "primary_contact_name": "Jane Smith"
}
```

**Response:** `200 OK`

```json
{
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "legal_name": "Acme Corporation Ltd.",
  "trading_name": "Acme Corporation",
  "updated_at": "2026-05-14T11:00:00Z"
}
```

**Immutable Fields:**

- `supplier_id`, `tax_id`, `country_of_registration`, `created_at`, `created_by`

**Authorization:**

- Suppliers can only update their own profile

---

### Transition Supplier Status

Change supplier status (admin-only operation).

**Endpoint:** `PATCH /suppliers/{supplier_id}/status`  
**Role(s):** `admin`

**Request Body:**

```json
{
  "new_status": "APPROVED",
  "reason": "All compliance documents verified"
}
```

**Valid Transitions:**

| From Status | To Status |
|---|---|
| `PENDING` | `UNDER_REVIEW` |
| `UNDER_REVIEW` | `APPROVED`, `REJECTED`, `PENDING` |
| `APPROVED` | `SUSPENDED` |
| `SUSPENDED` | `APPROVED` |

**Response:** `200 OK`

```json
{
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "status": "APPROVED",
  "transitioned_at": "2026-05-14T12:00:00Z",
  "transitioned_by": "admin@company.com"
}
```

**Error Cases:**

- `422 Unprocessable Entity` with `INVALID_STATUS_TRANSITION` if transition is not allowed

---

## Compliance Documents

### Upload Compliance Document

Upload a compliance document for verification.

**Endpoint:** `POST /suppliers/{supplier_id}/documents`  
**Role(s):** `supplier` (can only upload to own profile)

**Request Body:**

```json
{
  "document_type": "TAX_CERT",
  "document_url": "https://storage.example.com/docs/tax-cert-acme.pdf",
  "expiry_date": "2027-12-31"
}
```

**Document Types:**

- `TAX_CERT` — Tax registration certificate
- `INSURANCE` — General liability insurance
- `BANK_LETTER` — Bank reference letter
- `ISO_CERT` — ISO 9001 or other quality certifications
- `FINANCIAL_STATEMENT` — Audited financial statements

**Response:** `201 Created`

```json
{
  "document_id": "9b7d8c3a-1234-5678-9abc-def012345678",
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "document_type": "TAX_CERT",
  "document_url": "https://storage.example.com/docs/tax-cert-acme.pdf?signature=...&expires=1746451500",
  "expiry_date": "2027-12-31",
  "is_verified": false,
  "uploaded_at": "2026-05-14T13:00:00Z"
}
```

> **Note:** The `document_url` in the response is pre-signed with a 15-minute TTL for secure access.

**Authorization:**

- Suppliers can only upload documents to their own profile

---

### List Supplier Documents

Retrieve all compliance documents for a supplier.

**Endpoint:** `GET /suppliers/{supplier_id}/documents`  
**Role(s):** `admin`, `buyer`

**Response:** `200 OK`

```json
{
  "documents": [
    {
      "document_id": "9b7d8c3a-1234-5678-9abc-def012345678",
      "document_type": "TAX_CERT",
      "document_url": "https://storage.example.com/docs/tax-cert-acme.pdf?signature=...&expires=1746451500",
      "expiry_date": "2027-12-31",
      "is_verified": true,
      "verified_by": "compliance@company.com",
      "verified_at": "2026-05-14T14:00:00Z",
      "uploaded_at": "2026-05-14T13:00:00Z"
    }
  ]
}
```

---

### Verify Compliance Document

Mark a document as verified (compliance officer action).

**Endpoint:** `PATCH /suppliers/{supplier_id}/documents/{document_id}/verify`  
**Role(s):** `admin`

**Request Body:**

```json
{
  "is_verified": true
}
```

**Response:** `200 OK`

```json
{
  "document_id": "9b7d8c3a-1234-5678-9abc-def012345678",
  "is_verified": true,
  "verified_by": "compliance@company.com",
  "verified_at": "2026-05-14T14:00:00Z"
}
```

**Business Rules:**

- Once verified, a document cannot be unverified (immutable)
- If a document needs to be replaced, the supplier must upload a new one

---

## Category Mappings

### Add Category Capability

Link a supplier to a procurement category.

**Endpoint:** `POST /suppliers/{supplier_id}/categories`  
**Role(s):** `admin`, `supplier` (can only add to own profile)

**Request Body:**

```json
{
  "category_code": "IT_HARDWARE",
  "category_name": "IT Hardware & Equipment",
  "is_primary": true
}
```

**Response:** `201 Created`

```json
{
  "mapping_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "category_code": "IT_HARDWARE",
  "category_name": "IT Hardware & Equipment",
  "is_primary": true,
  "added_at": "2026-05-14T15:00:00Z"
}
```

**Business Rules:**

- A supplier can have multiple categories
- Only one category can be marked as `is_primary = true` (application-enforced)

---

### List Supplier Categories

Retrieve all category mappings for a supplier.

**Endpoint:** `GET /suppliers/{supplier_id}/categories`  
**Role(s):** `admin`, `buyer`

**Response:** `200 OK`

```json
{
  "categories": [
    {
      "mapping_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
      "category_code": "IT_HARDWARE",
      "category_name": "IT Hardware & Equipment",
      "is_primary": true,
      "added_at": "2026-05-14T15:00:00Z"
    },
    {
      "mapping_id": "5f9b8d4c-6789-0123-bcde-fg4567890123",
      "category_code": "SOFTWARE_LICENSES",
      "category_name": "Software Licenses & SaaS",
      "is_primary": false,
      "added_at": "2026-05-14T15:05:00Z"
    }
  ]
}
```

---

### Remove Category Mapping

Remove a category capability from a supplier.

**Endpoint:** `DELETE /suppliers/{supplier_id}/categories/{mapping_id}`  
**Role(s):** `admin`

**Response:** `204 No Content`

---

## Eligibility Check (Internal)

### Check Supplier Eligibility

**Internal API — Called by Sourcing Event Service Only**

Validate supplier eligibility in real time. Returns eligibility status and blocking reasons.

**Endpoint:** `GET /suppliers/{supplier_id}/eligibility`  
**Role(s):** Service-to-service (requires JWT + internal API key)

**Request Headers:**

```http
Authorization: Bearer <jwt_token>
X-Internal-Api-Key: <secret>
X-Correlation-ID: <correlation_id>
```

**Response (Eligible):** `200 OK`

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

**Response (Ineligible):** `200 OK`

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

**Blocking Reasons:**

| Blocking Reason | Description |
|---|---|
| `SUPPLIER_NOT_APPROVED` | Status is not `APPROVED` |
| `EXPIRED_COMPLIANCE_DOCUMENT` | One or more documents past expiry date |
| `UNVERIFIED_COMPLIANCE_DOCUMENT` | Required docs not yet verified |
| `MISSING_BANKING_INFO` | No banking record on file |
| `SUSPENDED` | Explicitly suspended by compliance officer |

**Error Cases:**

- `404 Not Found` if supplier does not exist
- `401 Unauthorized` if JWT is invalid
- `403 Forbidden` if internal API key is invalid or missing

**Authentication:**

This endpoint requires **dual authentication**:
1. Valid JWT token with any role
2. Valid `X-Internal-Api-Key` header matching the internal API key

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

Check if the service is ready to accept traffic (database connected).

**Endpoint:** `GET /health/ready`  
**Authentication:** None

**Response:** `200 OK`

```json
{
  "status": "ready",
  "checks": {
    "database": "ok"
  },
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Readiness Check Details:**

- **database:** Verifies connection to `supplier_db` schema by executing `SELECT 1`

If the database check fails, the service returns `503 Service Unavailable`.

---

## Error Response Format

All error responses follow a consistent format:

```json
{
  "error": {
    "code": "DUPLICATE_TAX_ID",
    "message": "A supplier with this tax ID already exists.",
    "details": [
      {
        "field": "tax_id",
        "reason": "Duplicate value",
        "existing_supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
      }
    ],
    "correlation_id": "abc123xyz",
    "timestamp": "2026-05-13T10:00:00Z"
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
| `409 Conflict` | Duplicate record (e.g., duplicate tax_id or email) |
| `422 Unprocessable Entity` | Business rule violation (e.g., invalid status transition) |
| `429 Too Many Requests` | Rate limit exceeded |
| `503 Service Unavailable` | Database unreachable |

### Common Error Codes

| Error Code | HTTP Status | Description |
|---|---|---|
| `DUPLICATE_TAX_ID` | 409 | Tax ID already registered |
| `DUPLICATE_EMAIL` | 409 | Email already registered |
| `INVALID_STATUS_TRANSITION` | 422 | Attempted status transition not allowed |
| `SUPPLIER_NOT_FOUND` | 404 | Supplier ID does not exist |
| `DOCUMENT_NOT_FOUND` | 404 | Document ID does not exist |
| `CATEGORY_NOT_FOUND` | 404 | Category mapping ID does not exist |
| `UNAUTHORIZED_ACCESS` | 403 | Supplier trying to access another supplier's data |

---

*End of API Endpoints Document*
