# Sourcing Event Service — Data Model

> **Service:** Sourcing Event Service (Service B)  
> **Technology Stack:** Python / FastAPI  
> **Database:** SQL Server Express (`sourcing_db` schema)  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [Database Schema Overview](#database-schema-overview)
2. [Table Definitions](#table-definitions)
3. [Relationships & Constraints](#relationships--constraints)
4. [Indexing Strategy](#indexing-strategy)
5. [Data Conventions](#data-conventions)

---

## Database Schema Overview

The Sourcing Event Service uses the **`sourcing_db`** schema containing the following tables:

| Table | Purpose |
|---|---|
| `sourcing_events` | Core event records with lifecycle state |
| `event_invitations` | Supplier invitations with eligibility snapshots |
| `bids` | Bid submissions from invited suppliers |
| `event_audit_log` | Immutable audit trail of all event actions |

### Schema Isolation

- **No cross-schema joins:** The `sourcing_db` schema does not join with the `supplier_db` schema from the Supplier Master Service
- **Supplier references:** Supplier IDs are stored as `UNIQUEIDENTIFIER` foreign keys to the Supplier Master Service, but validated via REST API calls, not database constraints
- **Eligibility snapshots:** JSON snapshots of supplier eligibility responses are stored at invitation and bid submission time to maintain audit integrity

---

## Table Definitions

### Table: `sourcing_events`

Core table for sourcing event records. Each event progresses through a defined lifecycle state machine.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `event_id` | `UNIQUEIDENTIFIER` | PK, DEFAULT NEWID() | Unique event identifier |
| `event_reference` | `NVARCHAR(50)` | NOT NULL, UNIQUE | Human-readable reference (e.g., `RFQ-2026-0045`) |
| `title` | `NVARCHAR(500)` | NOT NULL | Event title |
| `description` | `NVARCHAR(MAX)` | NULLABLE | Full event description / scope |
| `event_type` | `NVARCHAR(30)` | NOT NULL | `RFQ`, `RFP`, `REVERSE_AUCTION` |
| `category_code` | `NVARCHAR(50)` | NOT NULL | Target procurement category |
| `status` | `NVARCHAR(30)` | NOT NULL | `DRAFT`, `PUBLISHED`, `BIDDING_OPEN`, `BIDDING_CLOSED`, `AWARDED`, `CANCELLED` |
| `bidding_opens_at` | `DATETIME2` | NULLABLE | Scheduled bidding open time |
| `bidding_closes_at` | `DATETIME2` | NULLABLE | Bid submission deadline |
| `currency` | `NCHAR(3)` | NOT NULL | ISO 4217 currency for bids |
| `budget_ceiling` | `DECIMAL(18,2)` | NULLABLE | Optional maximum budget (confidential) |
| `created_by` | `NVARCHAR(100)` | NOT NULL | Category manager identity |
| `awarded_to_supplier_id` | `UNIQUEIDENTIFIER` | NULLABLE | Supplier ID of winner |
| `awarded_at` | `DATETIME2` | NULLABLE | Award decision timestamp |
| `created_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Record creation timestamp |
| `updated_at` | `DATETIME2` | NOT NULL | Last modified timestamp |

**Valid Status Transitions:**

| From Status | To Status | Condition |
|---|---|---|
| `DRAFT` | `PUBLISHED` | All required fields populated |
| `DRAFT` | `CANCELLED` | Buyer cancellation |
| `PUBLISHED` | `BIDDING_OPEN` | `bidding_opens_at` timestamp reached |
| `PUBLISHED` | `CANCELLED` | Buyer cancellation |
| `BIDDING_OPEN` | `BIDDING_CLOSED` | `bidding_closes_at` timestamp reached |
| `BIDDING_CLOSED` | `AWARDED` | Winner selected |
| `BIDDING_CLOSED` | `CANCELLED` | Buyer cancellation |

---

### Table: `event_invitations`

Tracks supplier invitations to sourcing events. Each invitation includes an eligibility snapshot capturing the supplier's compliance state at invitation time.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `invitation_id` | `UNIQUEIDENTIFIER` | PK | Unique invitation ID |
| `event_id` | `UNIQUEIDENTIFIER` | FK → sourcing_events | Parent event |
| `supplier_id` | `UNIQUEIDENTIFIER` | NOT NULL | Supplier ID (from Supplier Master Service) |
| `eligibility_snapshot` | `NVARCHAR(MAX)` | NOT NULL | JSON snapshot of eligibility response at invitation time |
| `invitation_status` | `NVARCHAR(30)` | NOT NULL | `SENT`, `ACCEPTED`, `DECLINED`, `WITHDRAWN` |
| `invited_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Invitation timestamp |
| `responded_at` | `DATETIME2` | NULLABLE | Supplier response timestamp |
| `invited_by` | `NVARCHAR(100)` | NOT NULL | Identity of inviting buyer |

**Eligibility Snapshot Example:**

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

> **Design Note:** The `eligibility_snapshot` stores the full eligibility response from the Supplier Master Service at the moment of invitation. This ensures the audit trail reflects eligibility state at invitation time, not current state.

**Constraints:**

- **Unique invitation per supplier per event:** `UNIQUE(event_id, supplier_id)`
- **Invitation status transitions:** `SENT` → `ACCEPTED` or `DECLINED`, buyer can transition to `WITHDRAWN`

---

### Table: `bids`

Stores bid submissions from suppliers. Each bid includes an eligibility snapshot capturing the supplier's compliance state at bid submission time.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `bid_id` | `UNIQUEIDENTIFIER` | PK | Unique bid ID |
| `event_id` | `UNIQUEIDENTIFIER` | FK → sourcing_events | Parent event |
| `supplier_id` | `UNIQUEIDENTIFIER` | NOT NULL | Bidding supplier (from Supplier Master Service) |
| `invitation_id` | `UNIQUEIDENTIFIER` | FK → event_invitations | Must reference a valid `ACCEPTED` invitation |
| `bid_amount` | `DECIMAL(18,2)` | NOT NULL | Bid value |
| `currency` | `NCHAR(3)` | NOT NULL | Should match event currency |
| `technical_proposal_url` | `NVARCHAR(1000)` | NULLABLE | Attached technical proposal document |
| `notes` | `NVARCHAR(MAX)` | NULLABLE | Supplier notes |
| `is_withdrawn` | `BIT` | NOT NULL, DEFAULT 0 | Withdrawal flag (soft delete) |
| `eligibility_snapshot` | `NVARCHAR(MAX)` | NOT NULL | JSON snapshot of eligibility at bid submission time |
| `submitted_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Submission timestamp |
| `updated_at` | `DATETIME2` | NOT NULL | Last modification timestamp |

**Eligibility Snapshot Example:**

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

**Constraints:**

- **One active bid per supplier per event:** `UNIQUE(event_id, supplier_id) WHERE is_withdrawn = 0`
- **Currency must match event currency:** Application-level validation
- **Bid amount must be positive:** `CHECK (bid_amount > 0)`
- **Can only bid on `ACCEPTED` invitations:** Application-level validation via foreign key to `invitation_id`

**Business Rules:**

- Bids can only be submitted when event status is `BIDDING_OPEN`
- Suppliers can update their bid before the `bidding_closes_at` deadline
- Withdrawn bids are soft-deleted (`is_withdrawn = 1`) and remain in audit trail
- Eligibility is re-checked in real-time at bid submission (not cached)

---

### Table: `event_audit_log`

Immutable audit log capturing all state changes and actions within the Sourcing Event Service.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `log_id` | `UNIQUEIDENTIFIER` | PK | Unique log entry ID |
| `event_id` | `UNIQUEIDENTIFIER` | FK → sourcing_events | Affected event |
| `action` | `NVARCHAR(100)` | NOT NULL | e.g., `EVENT_PUBLISHED`, `SUPPLIER_INVITED`, `BID_SUBMITTED`, `EVENT_AWARDED` |
| `actor_id` | `NVARCHAR(100)` | NOT NULL | Identity of performing user |
| `actor_role` | `NVARCHAR(50)` | NOT NULL | Role claim at time of action (`buyer`, `supplier`, `admin`) |
| `payload` | `NVARCHAR(MAX)` | NULLABLE | JSON context (bid amount, supplier ID, etc.) |
| `performed_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Event timestamp |
| `correlation_id` | `NVARCHAR(100)` | NULLABLE | Distributed trace correlation ID |

**Common Action Types:**

| Action | Triggered By | Payload Example |
|---|---|---|
| `EVENT_CREATED` | Buyer creates event | `{"event_id": "uuid", "title": "..."}` |
| `EVENT_PUBLISHED` | Buyer publishes event | `{"event_id": "uuid", "status": "PUBLISHED"}` |
| `SUPPLIER_INVITED` | Buyer invites supplier | `{"supplier_id": "uuid", "invitation_id": "uuid"}` |
| `INVITATION_ACCEPTED` | Supplier accepts invitation | `{"invitation_id": "uuid"}` |
| `BID_SUBMITTED` | Supplier submits bid | `{"bid_id": "uuid", "bid_amount": 50000.00}` |
| `BID_UPDATED` | Supplier updates bid | `{"bid_id": "uuid", "old_amount": 50000, "new_amount": 48000}` |
| `BID_WITHDRAWN` | Supplier withdraws bid | `{"bid_id": "uuid"}` |
| `EVENT_AWARDED` | Buyer awards event | `{"event_id": "uuid", "supplier_id": "uuid", "bid_id": "uuid"}` |
| `EVENT_CANCELLED` | Buyer cancels event | `{"event_id": "uuid", "reason": "..."}` |

**Correlation ID Usage:**

The `correlation_id` field enables distributed tracing across the Sourcing Event Service and Supplier Master Service. Every REST call to the Supplier Master Service propagates the same correlation ID, allowing end-to-end trace reconstruction.

---

## Relationships & Constraints

### Entity Relationship Diagram

```
┌─────────────────────┐
│  sourcing_events    │
│  PK: event_id       │
└──────────┬──────────┘
           │
           │ 1:N
           │
           ▼
┌─────────────────────┐
│ event_invitations   │
│ PK: invitation_id   │
│ FK: event_id        │
└──────────┬──────────┘
           │
           │ 1:N
           │
           ▼
┌─────────────────────┐
│       bids          │
│ PK: bid_id          │
│ FK: event_id        │
│ FK: invitation_id   │
└─────────────────────┘

┌─────────────────────┐
│  event_audit_log    │
│ PK: log_id          │
│ FK: event_id        │
└─────────────────────┘
```

### Foreign Key Constraints

| Child Table | Foreign Key | Parent Table | On Delete |
|---|---|---|---|
| `event_invitations` | `event_id` | `sourcing_events` | CASCADE |
| `bids` | `event_id` | `sourcing_events` | CASCADE |
| `bids` | `invitation_id` | `event_invitations` | CASCADE |
| `event_audit_log` | `event_id` | `sourcing_events` | CASCADE |

> **Note:** `supplier_id` fields are **not** foreign keys to the Supplier Master Service database. They are validated via REST API calls at runtime.

---

## Indexing Strategy

### Primary Indexes

All tables use `UNIQUEIDENTIFIER` (UUID) primary keys with clustered indexes.

### Recommended Secondary Indexes

| Table | Index | Columns | Purpose |
|---|---|---|---|
| `sourcing_events` | `IX_events_status_category` | `(status, category_code)` | List events by status and category (common filter) |
| `sourcing_events` | `IX_events_created_by` | `(created_by)` | List events by buyer |
| `sourcing_events` | `IX_events_bidding_closes` | `(bidding_closes_at)` WHERE `status = 'BIDDING_OPEN'` | Identify events nearing deadline |
| `event_invitations` | `IX_invitations_event_supplier` | `(event_id, supplier_id)` UNIQUE | Enforce one invitation per supplier per event |
| `event_invitations` | `IX_invitations_supplier` | `(supplier_id, invitation_status)` | List invitations for a supplier |
| `bids` | `IX_bids_event` | `(event_id)` WHERE `is_withdrawn = 0` | List active bids for an event |
| `bids` | `IX_bids_supplier` | `(supplier_id)` WHERE `is_withdrawn = 0` | List active bids by supplier |
| `event_audit_log` | `IX_audit_event` | `(event_id, performed_at DESC)` | Retrieve audit trail chronologically |
| `event_audit_log` | `IX_audit_correlation` | `(correlation_id)` | Distributed tracing lookups |

---

## Data Conventions

### UUIDs as Primary Keys

- All primary keys use `UNIQUEIDENTIFIER` (UUID v4) to prevent enumeration attacks
- Generated by SQL Server via `DEFAULT NEWID()` or by application layer

### Timestamps

- All tables include `created_at` and `updated_at` columns (except audit log which uses `performed_at`)
- Timestamps stored as `DATETIME2` in UTC
- Application layer must ensure UTC normalization

### Soft Deletes

- Business records are **never hard-deleted** from the database
- Soft delete flags: `is_withdrawn` (bids), status transitions to `CANCELLED` (events)
- Withdrawn bids remain in the database for audit integrity

### JSON Snapshots

- Eligibility snapshots stored as `NVARCHAR(MAX)` containing valid JSON
- Application layer validates JSON schema on read
- Snapshots are immutable once written (no updates after insertion)

### Currency Codes

- All currency fields use ISO 4217 3-letter codes (e.g., `USD`, `EUR`, `GBP`)
- Stored as `NCHAR(3)` for fixed-length storage optimization

### Decimal Precision

- Monetary amounts stored as `DECIMAL(18,2)` (up to 16 digits, 2 decimal places)
- Application layer enforces positive value constraints

---

*End of Data Model Document*
