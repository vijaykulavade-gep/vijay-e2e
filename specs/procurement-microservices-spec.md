# Procurement Platform — Technical Specification
### Two-Microservice System: Supplier Master Service & Sourcing Event Service

---

> **Document Status:** Draft v1.0
> **Audience:** Architects & Tech Leads
> **Last Updated:** May 2026

---

## Table of Contents

1. [Business Context & Goals](#1-business-context--goals)
2. [System Architecture Overview](#2-system-architecture-overview)
3. [Personas & Role-Based Access](#3-personas--role-based-access)
4. [Service A — Supplier Master Service (Node.js)](#4-service-a--supplier-master-service-nodejs)
   - 4.1 Responsibilities
   - 4.2 Domain Model & Database Schema
   - 4.3 API Endpoint Definitions
5. [Service B — Sourcing Event Service (Python)](#5-service-b--sourcing-event-service-python)
   - 5.1 Responsibilities
   - 5.2 Domain Model & Database Schema
   - 5.3 API Endpoint Definitions
6. [Inter-Service Communication Flow](#6-inter-service-communication-flow)
7. [Security & Authentication](#7-security--authentication)
8. [Error Handling & Edge Cases](#8-error-handling--edge-cases)
9. [Shared Infrastructure & Cross-Cutting Concerns](#9-shared-infrastructure--cross-cutting-concerns)
10. [Deployment & Infrastructure Notes](#10-deployment--infrastructure-notes)
11. [Open Questions & Future Considerations](#11-open-questions--future-considerations)

---

## 1. Business Context & Goals

### Problem Statement

A global enterprise procurement team runs hundreds of sourcing events (RFQs, RFPs, reverse auctions) each quarter and onboards thousands of suppliers annually. The current state is fragmented:

| Pain Point | Root Cause |
|---|---|
| Duplicate supplier records | No single supplier master; spreadsheets + legacy portals |
| Missed compliance checks | Manual verification with no enforcement gate |
| Delayed event launches | No automated eligibility check before invitations |
| Poor audit trail | Bids not linked to auditable supplier profiles |

### Solution Goals

Build a **digital backbone** that connects **supplier identity** with **sourcing event execution** so that:

- Only verified, compliant suppliers are invited to bid.
- Every bid is tied to an auditable supplier profile.
- All state changes are traceable end-to-end across services.

### In-Scope Capabilities

1. Onboard and verify new suppliers (company details, tax/compliance documents, banking info, category capabilities).
2. Create sourcing events and invite only onboarded, compliant suppliers to participate.
3. Allow invited suppliers to submit bids against published events.
4. Award an event to a supplier and surface a unified audit trail.

---

## 2. System Architecture Overview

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

### Key Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Communication style | Synchronous REST | Real-time eligibility validation required before state changes |
| Database isolation | Separate logical schemas | Service autonomy; no cross-schema joins |
| Auth strategy | JWT with role claims | Stateless, portable across services |
| API documentation | OpenAPI/Swagger auto-published | Self-service for consuming teams |
| Language per service | Node.js (Service A), Python/FastAPI (Service B) | Per business requirement |

---

## 3. Personas & Role-Based Access

| Persona | JWT Role Claim | Primary Actions |
|---|---|---|
| **Procurement Category Manager** | `buyer` | Create events, invite suppliers, review bids, award events |
| **Supplier Admin** | `supplier` | Complete onboarding, submit bids, view own event invitations |
| **Compliance Officer** | `admin` | Approve/block suppliers, view compliance documents |
| **Platform SRE** | `admin` | Access health endpoints, metrics, and distributed traces |

> **Note:** Role claims are embedded in the JWT payload as `"roles": ["buyer"]`. Each endpoint enforces role authorization as the first gate after token validation.

---

## 4. Service A — Supplier Master Service (Node.js)

### 4.1 Responsibilities

- Maintain the **single source of truth** for supplier identity.
- Manage the full supplier lifecycle: `PENDING → UNDER_REVIEW → APPROVED / REJECTED / SUSPENDED`.
- Expose a **supplier eligibility check** endpoint consumed by Service B.
- Enforce compliance document validity (expiry tracking, mandatory fields).
- Maintain category capability mappings per supplier.

### Supplier Lifecycle State Machine

```
                    ┌─────────┐
          register  │         │
         ──────────►│ PENDING │
                    │         │
                    └────┬────┘
                         │ submit docs
                         ▼
                  ┌─────────────┐
                  │ UNDER_REVIEW│◄──── resubmit docs
                  └──────┬──────┘
                         │
              ┌──────────┴──────────┐
              │                     │
              ▼                     ▼
         ┌──────────┐         ┌──────────┐
         │ APPROVED │         │ REJECTED │
         └────┬─────┘         └──────────┘
              │
              │ compliance breach
              ▼
         ┌──────────┐
         │ SUSPENDED│
         └──────────┘
```

### 4.2 Domain Model & Database Schema

#### Schema: `supplier_db`

---

**Table: `suppliers`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `supplier_id` | `UNIQUEIDENTIFIER` | PK, DEFAULT NEWID() | Unique supplier identifier |
| `legal_name` | `NVARCHAR(255)` | NOT NULL | Registered legal entity name |
| `trading_name` | `NVARCHAR(255)` | NULLABLE | DBA / trading name |
| `tax_id` | `NVARCHAR(50)` | NOT NULL, UNIQUE | EIN / VAT / GST registration number |
| `country_of_registration` | `NCHAR(2)` | NOT NULL | ISO 3166-1 alpha-2 country code |
| `status` | `NVARCHAR(20)` | NOT NULL | `PENDING`, `UNDER_REVIEW`, `APPROVED`, `REJECTED`, `SUSPENDED` |
| `primary_contact_email` | `NVARCHAR(255)` | NOT NULL, UNIQUE | Primary contact email |
| `primary_contact_name` | `NVARCHAR(255)` | NOT NULL | Primary contact full name |
| `website_url` | `NVARCHAR(500)` | NULLABLE | Company website |
| `created_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Record creation timestamp |
| `updated_at` | `DATETIME2` | NOT NULL | Last modified timestamp |
| `created_by` | `NVARCHAR(100)` | NOT NULL | Identity of registering user |

---

**Table: `supplier_compliance_documents`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `document_id` | `UNIQUEIDENTIFIER` | PK | Unique document ID |
| `supplier_id` | `UNIQUEIDENTIFIER` | FK → suppliers | Parent supplier |
| `document_type` | `NVARCHAR(50)` | NOT NULL | `TAX_CERT`, `INSURANCE`, `BANK_LETTER`, `ISO_CERT`, etc. |
| `document_url` | `NVARCHAR(1000)` | NOT NULL | Secure storage URL |
| `expiry_date` | `DATE` | NULLABLE | Document expiry (null = non-expiring) |
| `is_verified` | `BIT` | NOT NULL, DEFAULT 0 | Compliance officer approval flag |
| `verified_by` | `NVARCHAR(100)` | NULLABLE | Identity of approving officer |
| `verified_at` | `DATETIME2` | NULLABLE | Verification timestamp |
| `uploaded_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Upload timestamp |

---

**Table: `supplier_categories`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `mapping_id` | `UNIQUEIDENTIFIER` | PK | Unique mapping ID |
| `supplier_id` | `UNIQUEIDENTIFIER` | FK → suppliers | Parent supplier |
| `category_code` | `NVARCHAR(50)` | NOT NULL | Procurement category code (UNSPSC or internal) |
| `category_name` | `NVARCHAR(255)` | NOT NULL | Human-readable category name |
| `is_primary` | `BIT` | NOT NULL, DEFAULT 0 | Primary category flag |
| `added_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | When mapping was added |

---

**Table: `supplier_banking_info`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `banking_id` | `UNIQUEIDENTIFIER` | PK | Unique banking record ID |
| `supplier_id` | `UNIQUEIDENTIFIER` | FK → suppliers, UNIQUE | One banking record per supplier |
| `bank_name` | `NVARCHAR(255)` | NOT NULL | Bank name |
| `account_number_encrypted` | `NVARCHAR(500)` | NOT NULL | AES-256 encrypted account number |
| `routing_number_encrypted` | `NVARCHAR(500)` | NOT NULL | AES-256 encrypted routing/sort code |
| `swift_code` | `NVARCHAR(20)` | NULLABLE | SWIFT/BIC for international transfers |
| `currency` | `NCHAR(3)` | NOT NULL | ISO 4217 currency code |
| `created_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Record creation timestamp |

---

**Table: `supplier_audit_log`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `log_id` | `UNIQUEIDENTIFIER` | PK | Unique log entry ID |
| `supplier_id` | `UNIQUEIDENTIFIER` | FK → suppliers | Affected supplier |
| `action` | `NVARCHAR(100)` | NOT NULL | e.g., `STATUS_CHANGED`, `DOCUMENT_UPLOADED`, `CATEGORY_ADDED` |
| `old_value` | `NVARCHAR(MAX)` | NULLABLE | JSON snapshot of previous state |
| `new_value` | `NVARCHAR(MAX)` | NULLABLE | JSON snapshot of new state |
| `performed_by` | `NVARCHAR(100)` | NOT NULL | Identity of actor |
| `performed_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Event timestamp |
| `correlation_id` | `NVARCHAR(100)` | NULLABLE | Distributed trace correlation ID |

---

### 4.3 API Endpoint Definitions

**Base URL:** `/api/v1`

#### Supplier Registration & Management

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/suppliers` | `admin`, `supplier` | Register a new supplier |
| `GET` | `/suppliers` | `admin`, `buyer` | List suppliers (paginated, filterable by status/category) |
| `GET` | `/suppliers/{supplier_id}` | `admin`, `buyer`, `supplier` | Get supplier profile by ID |
| `PATCH` | `/suppliers/{supplier_id}` | `admin`, `supplier` | Update supplier profile fields |
| `PATCH` | `/suppliers/{supplier_id}/status` | `admin` | Transition supplier status (approve/reject/suspend) |

#### Compliance Documents

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/suppliers/{supplier_id}/documents` | `supplier` | Upload a compliance document |
| `GET` | `/suppliers/{supplier_id}/documents` | `admin`, `buyer` | List documents for a supplier |
| `PATCH` | `/suppliers/{supplier_id}/documents/{document_id}/verify` | `admin` | Mark a document as verified |

#### Category Mappings

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/suppliers/{supplier_id}/categories` | `admin`, `supplier` | Add a category capability |
| `GET` | `/suppliers/{supplier_id}/categories` | `admin`, `buyer` | List supplier category mappings |
| `DELETE` | `/suppliers/{supplier_id}/categories/{mapping_id}` | `admin` | Remove a category mapping |

#### Eligibility Check (Internal — Called by Service B)

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `GET` | `/suppliers/{supplier_id}/eligibility` | Service-to-service (internal API key + JWT) | Returns eligibility status and blocking reasons |

**Eligibility Response Contract:**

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

Possible `blocking_reasons` values:
- `SUPPLIER_NOT_APPROVED` — Status is not `APPROVED`
- `EXPIRED_COMPLIANCE_DOCUMENT` — One or more docs past expiry date
- `UNVERIFIED_COMPLIANCE_DOCUMENT` — Required docs not yet verified
- `MISSING_BANKING_INFO` — No banking record on file
- `SUSPENDED` — Explicitly suspended by compliance officer

#### Health Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health/live` | None | Liveness probe — is the process running? |
| `GET` | `/health/ready` | None | Readiness probe — DB connected, dependencies reachable? |

---

## 5. Service B — Sourcing Event Service (Python)

### 5.1 Responsibilities

- Own the full lifecycle of a **sourcing event**: `DRAFT → PUBLISHED → BIDDING_OPEN → BIDDING_CLOSED → AWARDED / CANCELLED`.
- Invite only **eligible suppliers** — validated in real time against Service A before sending invitations.
- Accept and manage bid submissions from invited, eligible suppliers.
- Record award decisions linked to an auditable supplier profile.
- Never permit a state transition that involves a supplier without a successful eligibility check.

### Event Lifecycle State Machine

```
                   ┌───────┐
          create   │       │
         ─────────►│ DRAFT │
                   │       │
                   └───┬───┘
                       │ publish
                       ▼
                ┌────────────┐
                │  PUBLISHED │  (visible, invitations sent)
                └─────┬──────┘
                      │ open bidding window
                      ▼
              ┌────────────────┐
              │ BIDDING_OPEN   │  (bids accepted)
              └───────┬────────┘
                      │ deadline reached
                      ▼
             ┌────────────────┐
             │ BIDDING_CLOSED │  (evaluation phase)
             └───────┬────────┘
                     │
           ┌─────────┴─────────┐
           │                   │
           ▼                   ▼
      ┌─────────┐        ┌───────────┐
      │ AWARDED │        │ CANCELLED │
      └─────────┘        └───────────┘
```

### 5.2 Domain Model & Database Schema

#### Schema: `sourcing_db`

---

**Table: `sourcing_events`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `event_id` | `UNIQUEIDENTIFIER` | PK, DEFAULT NEWID() | Unique event identifier |
| `event_reference` | `NVARCHAR(50)` | NOT NULL, UNIQUE | Human-readable reference (e.g., `RFQ-2026-0045`) |
| `title` | `NVARCHAR(500)` | NOT NULL | Event title |
| `description` | `NVARCHAR(MAX)` | NULLABLE | Full event description / scope |
| `event_type` | `NVARCHAR(30)` | NOT NULL | `RFQ`, `RFP`, `REVERSE_AUCTION` |
| `category_code` | `NVARCHAR(50)` | NOT NULL | Target procurement category |
| `status` | `NVARCHAR(30)` | NOT NULL | See state machine above |
| `bidding_opens_at` | `DATETIME2` | NULLABLE | Scheduled bidding open time |
| `bidding_closes_at` | `DATETIME2` | NULLABLE | Bid submission deadline |
| `currency` | `NCHAR(3)` | NOT NULL | ISO 4217 currency for bids |
| `budget_ceiling` | `DECIMAL(18,2)` | NULLABLE | Optional maximum budget (confidential) |
| `created_by` | `NVARCHAR(100)` | NOT NULL | Category manager identity |
| `awarded_to_supplier_id` | `UNIQUEIDENTIFIER` | NULLABLE | Supplier ID of winner |
| `awarded_at` | `DATETIME2` | NULLABLE | Award decision timestamp |
| `created_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Record creation timestamp |
| `updated_at` | `DATETIME2` | NOT NULL | Last modified timestamp |

---

**Table: `event_invitations`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `invitation_id` | `UNIQUEIDENTIFIER` | PK | Unique invitation ID |
| `event_id` | `UNIQUEIDENTIFIER` | FK → sourcing_events | Parent event |
| `supplier_id` | `UNIQUEIDENTIFIER` | NOT NULL | Supplier ID (from Service A) |
| `eligibility_snapshot` | `NVARCHAR(MAX)` | NOT NULL | JSON snapshot of eligibility response at invitation time |
| `invitation_status` | `NVARCHAR(30)` | NOT NULL | `SENT`, `ACCEPTED`, `DECLINED`, `WITHDRAWN` |
| `invited_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Invitation timestamp |
| `responded_at` | `DATETIME2` | NULLABLE | Supplier response timestamp |
| `invited_by` | `NVARCHAR(100)` | NOT NULL | Identity of inviting buyer |

> **Design Note:** `eligibility_snapshot` stores the full eligibility response from Service A at the moment of invitation. This ensures the audit trail reflects eligibility state at invitation time, not current state.

---

**Table: `bids`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `bid_id` | `UNIQUEIDENTIFIER` | PK | Unique bid ID |
| `event_id` | `UNIQUEIDENTIFIER` | FK → sourcing_events | Parent event |
| `supplier_id` | `UNIQUEIDENTIFIER` | NOT NULL | Bidding supplier (from Service A) |
| `invitation_id` | `UNIQUEIDENTIFIER` | FK → event_invitations | Must reference a valid `ACCEPTED` invitation |
| `bid_amount` | `DECIMAL(18,2)` | NOT NULL | Bid value |
| `currency` | `NCHAR(3)` | NOT NULL | Should match event currency |
| `technical_proposal_url` | `NVARCHAR(1000)` | NULLABLE | Attached technical proposal document |
| `notes` | `NVARCHAR(MAX)` | NULLABLE | Supplier notes |
| `is_withdrawn` | `BIT` | NOT NULL, DEFAULT 0 | Withdrawal flag |
| `eligibility_snapshot` | `NVARCHAR(MAX)` | NOT NULL | JSON snapshot of eligibility at bid submission time |
| `submitted_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Submission timestamp |
| `updated_at` | `DATETIME2` | NOT NULL | Last modification timestamp |

---

**Table: `event_audit_log`**

| Column | Type | Constraints | Description |
|---|---|---|---|
| `log_id` | `UNIQUEIDENTIFIER` | PK | Unique log entry ID |
| `event_id` | `UNIQUEIDENTIFIER` | FK → sourcing_events | Affected event |
| `action` | `NVARCHAR(100)` | NOT NULL | e.g., `EVENT_PUBLISHED`, `SUPPLIER_INVITED`, `BID_SUBMITTED`, `EVENT_AWARDED` |
| `actor_id` | `NVARCHAR(100)` | NOT NULL | Identity of performing user |
| `actor_role` | `NVARCHAR(50)` | NOT NULL | Role claim at time of action |
| `payload` | `NVARCHAR(MAX)` | NULLABLE | JSON context (bid amount, supplier ID, etc.) |
| `performed_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Event timestamp |
| `correlation_id` | `NVARCHAR(100)` | NULLABLE | Distributed trace correlation ID |

---

### 5.3 API Endpoint Definitions

**Base URL:** `/api/v1`

#### Sourcing Events

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/events` | `buyer` | Create a new sourcing event (starts in `DRAFT`) |
| `GET` | `/events` | `buyer`, `admin` | List events (paginated, filterable by status/category) |
| `GET` | `/events/{event_id}` | `buyer`, `admin`, `supplier` | Get event details |
| `PATCH` | `/events/{event_id}` | `buyer` | Update event metadata (only in `DRAFT`) |
| `PATCH` | `/events/{event_id}/status` | `buyer` | Transition event status |
| `DELETE` | `/events/{event_id}` | `buyer` | Soft-cancel an event (only in `DRAFT`) |

#### Supplier Invitations

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/events/{event_id}/invitations` | `buyer` | Invite a supplier — triggers eligibility check against Service A |
| `GET` | `/events/{event_id}/invitations` | `buyer`, `admin` | List all invitations for an event |
| `PATCH` | `/events/{event_id}/invitations/{invitation_id}` | `supplier` | Accept or decline invitation |
| `DELETE` | `/events/{event_id}/invitations/{invitation_id}` | `buyer` | Withdraw an invitation |

#### Bid Submission

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/events/{event_id}/bids` | `supplier` | Submit a bid — triggers eligibility re-check against Service A |
| `GET` | `/events/{event_id}/bids` | `buyer`, `admin` | List all bids for an event |
| `GET` | `/events/{event_id}/bids/{bid_id}` | `buyer`, `admin`, `supplier` | Get a specific bid (suppliers can only see own bids) |
| `PATCH` | `/events/{event_id}/bids/{bid_id}` | `supplier` | Update bid (only while `BIDDING_OPEN`) |
| `DELETE` | `/events/{event_id}/bids/{bid_id}` | `supplier` | Withdraw a bid (soft-delete, sets `is_withdrawn = true`) |

#### Award Decision

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `POST` | `/events/{event_id}/award` | `buyer` | Award event to a supplier, transitions event to `AWARDED` |
| `GET` | `/events/{event_id}/award` | `buyer`, `admin` | Get award details and rationale |

#### Audit Trail

| Method | Endpoint | Role(s) | Description |
|---|---|---|---|
| `GET` | `/events/{event_id}/audit` | `admin`, `buyer` | Full audit log for an event |

#### Health Endpoints

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `GET` | `/health/live` | None | Liveness probe |
| `GET` | `/health/ready` | None | Readiness probe — includes upstream Service A reachability check |

---

## 6. Inter-Service Communication Flow

### Communication Pattern

Service B calls Service A **synchronously over HTTP REST** at two critical gates:

| Gate | Trigger | Endpoint Called on Service A |
|---|---|---|
| **Invitation Gate** | Buyer attempts to invite a supplier to an event | `GET /api/v1/suppliers/{supplier_id}/eligibility` |
| **Bid Submission Gate** | Supplier attempts to submit a bid | `GET /api/v1/suppliers/{supplier_id}/eligibility` |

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

### Service-to-Service Authentication

- Service B sends requests to Service A using a **dedicated internal API key** passed as a request header: `X-Internal-Api-Key: <secret>`.
- Service A validates this key on the `/eligibility` endpoint in addition to JWT claims.
- The internal API key is stored as an environment variable (never hardcoded) and rotated via secrets management.

### Resilience Strategy

| Scenario | Behavior |
|---|---|
| Service A is unreachable (timeout) | Service B returns `503 Service Unavailable` with `ELIGIBILITY_CHECK_UNAVAILABLE` error code. Invitation/bid is **not** created. |
| Service A returns `404` for supplier | Service B returns `422 Unprocessable Entity` with `SUPPLIER_NOT_FOUND` error code |
| Service A returns `is_eligible: false` | Service B returns `422 Unprocessable Entity` with blocking reasons forwarded to caller |
| Service A responds slowly | Timeout of **3 seconds** enforced on eligibility call; treated as unavailable if exceeded |

---

## 7. Security & Authentication

### JWT Token Structure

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

> For `supplier` role tokens, `supplier_id` is populated and scopes data access to that supplier's records only.

### Auth Enforcement Rules

| Rule | Detail |
|---|---|
| All endpoints (except `/health/*`) require a valid JWT | 401 returned for missing or expired token |
| Role authorization checked after token validation | 403 returned for insufficient role |
| `supplier` role users are scoped to their own `supplier_id` | Attempts to read/write another supplier's data return 403 |
| Service-to-service calls use both JWT + internal API key | Dual-gate on `/eligibility` endpoint |

### Rate Limiting

| Endpoint Category | Limit | Window |
|---|---|---|
| Public-facing supplier registration | 10 requests | per minute per IP |
| Bid submission | 20 requests | per minute per supplier |
| General API endpoints | 100 requests | per minute per token |
| `/health/*` endpoints | No limit | — |

### CORS Policy

| Origin Type | Allowed Origin | Allowed Methods |
|---|---|---|
| Internal Buyer Portal | `https://buyer.procurement.internal` | GET, POST, PATCH, DELETE |
| External Supplier Portal | `https://suppliers.procurement.com` | GET, POST, PATCH |

### Data Security

- Banking account and routing numbers stored **AES-256 encrypted** at rest.
- Compliance document URLs are **pre-signed, time-limited** (e.g., 15-minute TTL) before being returned in API responses.
- All API traffic over **TLS 1.2+** (TLS 1.3 preferred).
- No PII or sensitive values logged in plain text; fields masked in structured logs.

---

## 8. Error Handling & Edge Cases

### Standard Error Response Format

Both services return a consistent error envelope:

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

### HTTP Status Code Convention

| Status | Usage |
|---|---|
| `200 OK` | Successful GET or PATCH |
| `201 Created` | Successful POST (resource created) |
| `204 No Content` | Successful DELETE |
| `400 Bad Request` | Malformed request body or missing required fields |
| `401 Unauthorized` | Missing or invalid JWT |
| `403 Forbidden` | Valid token but insufficient role or scope |
| `404 Not Found` | Resource does not exist |
| `409 Conflict` | Duplicate record (e.g., supplier with same tax_id already exists) |
| `422 Unprocessable Entity` | Business rule violation (e.g., ineligible supplier, invalid state transition) |
| `429 Too Many Requests` | Rate limit exceeded |
| `503 Service Unavailable` | Downstream dependency (Service A) unreachable |

### Key Edge Cases & Handling

| Scenario | Expected Behavior |
|---|---|
| Supplier changes status to `SUSPENDED` after being invited but before bidding | Bid submission gate re-checks eligibility in real time. Bid rejected with `SUPPLIER_SUSPENDED` reason. Invitation remains in audit trail. |
| Duplicate supplier registration (same `tax_id`) | `409 Conflict` returned. Existing record referenced in response. |
| Bid submitted after `bidding_closes_at` deadline | `422 Unprocessable Entity` with `BIDDING_WINDOW_CLOSED` error code. |
| Category manager tries to invite supplier outside event's category | `422 Unprocessable Entity` with `CATEGORY_MISMATCH` error code. |
| Buyer tries to award event with zero bids | `422 Unprocessable Entity` with `NO_BIDS_AVAILABLE` error code. |
| Compliance document expiry passes while event is active | Supplier becomes ineligible on next eligibility check (bid gate). Existing accepted invitation is not retroactively revoked but is flagged in audit log. |
| Event status transition attempted out of order (e.g., `DRAFT → AWARDED`) | `422 Unprocessable Entity` with `INVALID_STATE_TRANSITION` error code and allowed transitions listed. |
| Service A returns eligibility check with unexpected schema | Service B treats as `ELIGIBILITY_CHECK_UNAVAILABLE`, logs full response payload, returns `503`. |

---

## 9. Shared Infrastructure & Cross-Cutting Concerns

### Observability

Each service emits:

| Signal | Format / Standard | Notes |
|---|---|---|
| **Structured Logs** | JSON, written to stdout | Fields: `timestamp`, `level`, `service`, `correlation_id`, `user_id`, `action`, `duration_ms` |
| **Metrics** | Prometheus-compatible `/metrics` endpoint | Key metrics: request count, latency p50/p95/p99, error rates, eligibility check latency |
| **Distributed Traces** | OpenTelemetry (OTLP) | `correlation_id` / `trace_id` propagated in `X-Correlation-ID` header across service calls |

**A single bid submission can be traced end-to-end** by searching for its `correlation_id` across both services' log streams and trace spans.

### Database Conventions

- Migrations managed by a versioned migration tool (e.g., Flyway for Java/Python, db-migrate for Node.js).
- All tables include `created_at` and `updated_at` timestamps.
- Soft deletes used where applicable (`is_withdrawn`, `is_active` flags) — no hard `DELETE` on business records.
- UUIDs used as primary keys (not sequential integers) to avoid enumeration attacks.

### OpenAPI / Swagger

- Each service auto-publishes its OpenAPI 3.0 spec at `/docs` (Swagger UI) and `/openapi.json`.
- Specs should be versioned (`/api/v1`) to allow future non-breaking evolution.

---

## 10. Deployment & Infrastructure Notes

### Target Environment

| Component | Technology | Notes |
|---|---|---|
| Service A | Node.js (LTS) | Containerized via Docker |
| Service B | Python 3.11+ / FastAPI | Containerized via Docker |
| Database | SQL Server Express | Separate logical schemas; single instance acceptable for non-prod |
| Container Orchestration | Kubernetes (or Docker Compose for local/dev) | Health probes map to `/health/live` and `/health/ready` |
| Secrets Management | Environment variables / Vault (prod) | API keys, DB credentials, JWT secrets never hardcoded |
| TLS Termination | API Gateway / Ingress controller | Services communicate over internal network (HTTP acceptable intra-cluster) |

### Environment Strategy

| Environment | Purpose | Notes |
|---|---|---|
| `local` | Developer workstation | Docker Compose; mock Service A available for Service B dev |
| `dev` | Integration testing | Both services deployed; shared dev DB schemas |
| `staging` | Pre-production validation | Production-like data (anonymized); full observability stack |
| `production` | Live traffic | HA configuration; read replicas for reporting queries |

### Health Probe Behavior

| Probe | `/health/live` | `/health/ready` |
|---|---|---|
| **Service A** | Process running, event loop healthy | DB connection reachable |
| **Service B** | Process running | DB connection reachable **+ Service A `/health/live` reachable** |

> **Note:** Service B's readiness probe includes an upstream ping to Service A. If Service A is not reachable, Service B will report `not ready`, preventing traffic from being routed until the dependency recovers.

### Scaling Considerations

- Both services are **stateless** — horizontal scaling via replica increase is safe.
- The eligibility endpoint (`GET /suppliers/{id}/eligibility`) is a hot path. Consider **response caching** (TTL: 30–60 seconds) at the Service B layer using an in-memory store, with cache invalidation triggered by supplier status change webhooks (future enhancement).
- SQL Server Express has a 10 GB database size limit — plan for upgrade to SQL Server Standard for production workloads exceeding this.

---

## 11. Open Questions & Future Considerations

| # | Topic | Question / Decision Needed |
|---|---|---|
| 1 | **Async communication** | Should supplier status change events be published to a message bus (e.g., Azure Service Bus, RabbitMQ) so Service B can react without polling? This would support event-driven cache invalidation and notification flows. |
| 2 | **Eligibility caching** | What is an acceptable staleness window for eligibility data? 30 seconds? Real-time only? This drives the caching strategy. |
| 3 | **Notification service** | Out of scope for v1, but invitation/bid acknowledgements will need email/SMS. Define integration point. |
| 4 | **Reverse auction mechanics** | Current spec covers single-round bidding. Multi-round reverse auction (descending price rounds) requires additional event state and bid round modeling. |
| 5 | **Compliance document storage** | Where are documents stored (Azure Blob, S3, on-prem)? Pre-signed URL generation logic depends on this. |
| 6 | **Supplier self-service portal auth** | Are suppliers authenticated via the same identity provider as buyers, or a separate IdP? This affects JWT `iss` claim validation. |
| 7 | **SLA targets** | No specific SLA targets defined. Recommended baseline: eligibility check < 300ms p95, bid submission < 500ms p95. Confirm with product owner. |
| 8 | **Data residency** | Does the global procurement team have data residency requirements (EU GDPR, etc.) that affect where SQL Server and document storage are hosted? |

---

*End of Specification Document*

---
> **Revision History**
>
> | Version | Date | Author | Changes |
> |---|---|---|---|
> | 1.0 | May 2026 | — | Initial draft |
