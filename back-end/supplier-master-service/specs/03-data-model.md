# Supplier Master Service — Data Model

> **Service:** Supplier Master Service (Service A)  
> **Technology Stack:** Node.js  
> **Database:** SQL Server Express (`supplier_db` schema)  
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

The Supplier Master Service uses the **`supplier_db`** schema containing the following tables:

| Table | Purpose |
|---|---|
| `suppliers` | Core supplier records with lifecycle status |
| `supplier_compliance_documents` | Compliance documents (tax certs, insurance, ISO certs, etc.) |
| `supplier_categories` | Procurement category capabilities per supplier |
| `supplier_banking_info` | Encrypted banking information for payments |
| `supplier_audit_log` | Immutable audit trail of all supplier actions |

### Schema Isolation

- **No cross-schema joins:** The `supplier_db` schema does not join with the `sourcing_db` schema from the Sourcing Event Service
- **Data sovereignty:** All supplier-related data lives exclusively in this schema
- **API-based integration:** Sourcing Event Service accesses supplier data via REST APIs, not database queries

---

## Table Definitions

### Table: `suppliers`

Core table for supplier identity and lifecycle management.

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

**Status Definitions:**

| Status | Description | Entry Condition |
|---|---|---|
| `PENDING` | Supplier registered but no documents submitted | Initial registration |
| `UNDER_REVIEW` | Documents submitted, awaiting compliance review | Documents uploaded |
| `APPROVED` | Verified and eligible for sourcing events | Compliance officer approval |
| `REJECTED` | Failed verification | Compliance officer rejection |
| `SUSPENDED` | Temporarily blocked due to compliance breach | Admin suspension action |

**Constraints:**

- **Unique tax ID:** Prevents duplicate supplier registration
- **Unique email:** One primary contact per supplier

---

### Table: `supplier_compliance_documents`

Tracks compliance documents uploaded by suppliers and verified by compliance officers.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `document_id` | `UNIQUEIDENTIFIER` | PK | Unique document ID |
| `supplier_id` | `UNIQUEIDENTIFIER` | FK → suppliers | Parent supplier |
| `document_type` | `NVARCHAR(50)` | NOT NULL | `TAX_CERT`, `INSURANCE`, `BANK_LETTER`, `ISO_CERT`, etc. |
| `document_url` | `NVARCHAR(1000)` | NOT NULL | Secure storage URL (pre-signed for access) |
| `expiry_date` | `DATE` | NULLABLE | Document expiry (null = non-expiring) |
| `is_verified` | `BIT` | NOT NULL, DEFAULT 0 | Compliance officer approval flag |
| `verified_by` | `NVARCHAR(100)` | NULLABLE | Identity of approving officer |
| `verified_at` | `DATETIME2` | NULLABLE | Verification timestamp |
| `uploaded_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | Upload timestamp |

**Document Types:**

| Document Type | Description | Expiry Required? |
|---|---|---|
| `TAX_CERT` | Tax registration certificate | Yes |
| `INSURANCE` | General liability insurance | Yes |
| `BANK_LETTER` | Bank reference letter | No |
| `ISO_CERT` | ISO 9001 or other quality certifications | Yes |
| `FINANCIAL_STATEMENT` | Audited financial statements | No |

**Business Rules:**

- Suppliers can upload multiple documents of the same type (e.g., renewed insurance certificate)
- Only the **most recent verified document per type** is considered for eligibility
- Expired documents trigger `EXPIRED_COMPLIANCE_DOCUMENT` blocking reason in eligibility checks

---

### Table: `supplier_categories`

Maps suppliers to procurement categories they can serve.

| Column | Type | Constraints | Description |
|---|---|---|---|
| `mapping_id` | `UNIQUEIDENTIFIER` | PK | Unique mapping ID |
| `supplier_id` | `UNIQUEIDENTIFIER` | FK → suppliers | Parent supplier |
| `category_code` | `NVARCHAR(50)` | NOT NULL | Procurement category code (UNSPSC or internal) |
| `category_name` | `NVARCHAR(255)` | NOT NULL | Human-readable category name |
| `is_primary` | `BIT` | NOT NULL, DEFAULT 0 | Primary category flag |
| `added_at` | `DATETIME2` | NOT NULL, DEFAULT GETUTCDATE() | When mapping was added |

**Category Code Examples:**

| Category Code | Category Name |
|---|---|
| `IT_HARDWARE` | IT Hardware & Equipment |
| `SOFTWARE_LICENSES` | Software Licenses & SaaS |
| `CONSULTING` | Professional Consulting Services |
| `FACILITIES` | Facilities Management |

**Business Rules:**

- A supplier can have **multiple categories**
- **One primary category** per supplier (enforced at application level)
- Categories are used for:
  - Filtering suppliers when creating sourcing events
  - Validating category match at invitation gate
  - Reporting and analytics

---

### Table: `supplier_banking_info`

Securely stores encrypted banking information for payment processing.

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

**Encryption Strategy:**

- **Algorithm:** AES-256-CBC
- **Key Management:** Encryption key stored in secrets vault (Azure Key Vault, HashiCorp Vault)
- **Initialization Vector (IV):** Unique IV per field, stored alongside encrypted data
- **Access Control:** Only admins and payment processing systems can decrypt

**Example Encryption:**

```javascript
// Pseudo-code for encryption
const crypto = require('crypto');
const algorithm = 'aes-256-cbc';
const key = process.env.BANKING_ENCRYPTION_KEY; // 32 bytes
const iv = crypto.randomBytes(16);

function encrypt(text) {
  const cipher = crypto.createCipheriv(algorithm, Buffer.from(key), iv);
  let encrypted = cipher.update(text, 'utf8', 'hex');
  encrypted += cipher.final('hex');
  return `${iv.toString('hex')}:${encrypted}`; // Store IV with encrypted data
}
```

---

### Table: `supplier_audit_log`

Immutable audit log capturing all state changes and actions within the Supplier Master Service.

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

**Common Action Types:**

| Action | Triggered By | Payload Example |
|---|---|---|
| `SUPPLIER_REGISTERED` | Supplier self-registration | `{"legal_name": "Acme Corp", "tax_id": "..."}` |
| `STATUS_CHANGED` | Admin status transition | `{"old_status": "UNDER_REVIEW", "new_status": "APPROVED"}` |
| `DOCUMENT_UPLOADED` | Supplier uploads document | `{"document_id": "uuid", "document_type": "TAX_CERT"}` |
| `DOCUMENT_VERIFIED` | Admin verifies document | `{"document_id": "uuid", "verified_by": "admin@..."}` |
| `CATEGORY_ADDED` | Supplier or admin adds category | `{"category_code": "IT_HARDWARE"}` |
| `BANKING_INFO_ADDED` | Supplier submits banking info | `{"bank_name": "Chase Bank"}` |
| `ELIGIBILITY_CHECKED` | Sourcing Event Service calls eligibility API | `{"is_eligible": true, "correlation_id": "..."}` |

**Correlation ID Usage:**

The `correlation_id` field links actions across both services:

- When the Sourcing Event Service calls the `/eligibility` endpoint, the correlation ID is logged
- This enables end-to-end tracing: bid submission → eligibility check → supplier status change

---

## Relationships & Constraints

### Entity Relationship Diagram

```
┌─────────────────────┐
│     suppliers       │
│  PK: supplier_id    │
└──────────┬──────────┘
           │
           │ 1:N
           ├────────────────────┐
           │                    │
           ▼                    ▼
┌──────────────────────┐  ┌──────────────────────┐
│ supplier_compliance  │  │ supplier_categories  │
│     _documents       │  │                      │
│ PK: document_id      │  │ PK: mapping_id       │
│ FK: supplier_id      │  │ FK: supplier_id      │
└──────────────────────┘  └──────────────────────┘
           │
           │ 1:1
           ▼
┌──────────────────────┐
│ supplier_banking_info│
│ PK: banking_id       │
│ FK: supplier_id      │
│    (UNIQUE)          │
└──────────────────────┘

┌──────────────────────┐
│ supplier_audit_log   │
│ PK: log_id           │
│ FK: supplier_id      │
└──────────────────────┘
```

### Foreign Key Constraints

| Child Table | Foreign Key | Parent Table | On Delete |
|---|---|---|---|
| `supplier_compliance_documents` | `supplier_id` | `suppliers` | CASCADE |
| `supplier_categories` | `supplier_id` | `suppliers` | CASCADE |
| `supplier_banking_info` | `supplier_id` | `suppliers` | CASCADE |
| `supplier_audit_log` | `supplier_id` | `suppliers` | CASCADE |

**Cascade Behavior:**

- If a supplier is deleted (rare), all related documents, categories, banking info, and audit logs are also deleted
- In production, **soft deletes** are preferred (status transition to `DELETED`) to maintain audit integrity

---

## Indexing Strategy

### Primary Indexes

All tables use `UNIQUEIDENTIFIER` (UUID) primary keys with clustered indexes.

### Recommended Secondary Indexes

| Table | Index | Columns | Purpose |
|---|---|---|---|
| `suppliers` | `IX_suppliers_tax_id` | `(tax_id)` UNIQUE | Prevent duplicate registrations |
| `suppliers` | `IX_suppliers_email` | `(primary_contact_email)` UNIQUE | Prevent duplicate emails |
| `suppliers` | `IX_suppliers_status` | `(status)` | List suppliers by status |
| `suppliers` | `IX_suppliers_country` | `(country_of_registration)` | Filter by country |
| `supplier_compliance_documents` | `IX_docs_supplier` | `(supplier_id, document_type, uploaded_at DESC)` | Get latest docs per type |
| `supplier_compliance_documents` | `IX_docs_expiry` | `(expiry_date)` WHERE `is_verified = 1` | Find expiring documents |
| `supplier_categories` | `IX_categories_supplier` | `(supplier_id)` | List categories for a supplier |
| `supplier_categories` | `IX_categories_code` | `(category_code)` | Find suppliers by category |
| `supplier_banking_info` | `IX_banking_supplier` | `(supplier_id)` UNIQUE | One banking record per supplier |
| `supplier_audit_log` | `IX_audit_supplier` | `(supplier_id, performed_at DESC)` | Retrieve audit trail chronologically |
| `supplier_audit_log` | `IX_audit_correlation` | `(correlation_id)` | Distributed tracing lookups |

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
- Soft delete via status transition to `REJECTED` or `SUSPENDED`
- Audit log remains immutable even if supplier is soft-deleted

### Country Codes

- Stored as `NCHAR(2)` using ISO 3166-1 alpha-2 format (e.g., `US`, `GB`, `DE`)

### Currency Codes

- Stored as `NCHAR(3)` using ISO 4217 format (e.g., `USD`, `EUR`, `GBP`)

### Tax ID Format

- Stored as `NVARCHAR(50)` to accommodate various international formats
- No format validation at database level (application layer responsibility)

### Document URLs

- Stored as `NVARCHAR(1000)` to accommodate long pre-signed URLs
- URLs returned in API responses are **time-limited** (15-minute TTL)

---

*End of Data Model Document*
