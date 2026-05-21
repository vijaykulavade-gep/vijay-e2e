# Supplier Master Service — Introduction

> **Service:** Supplier Master Service (Service A)  
> **Technology Stack:** Node.js  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [Business Context & Goals](#business-context--goals)
2. [Service Responsibilities](#service-responsibilities)
3. [Supplier Lifecycle State Machine](#supplier-lifecycle-state-machine)
4. [Personas & Role-Based Access](#personas--role-based-access)

---

## Business Context & Goals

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

The Supplier Master Service is responsible for:

1. Onboarding new suppliers with complete company details, tax/compliance documents, banking information, and category capabilities
2. Managing the full supplier lifecycle from registration through approval to potential suspension
3. Verifying compliance documents and tracking expiry dates
4. Providing real-time eligibility checks to the Sourcing Event Service
5. Maintaining a complete audit trail of all supplier-related actions

---

## Service Responsibilities

The Supplier Master Service maintains the **single source of truth** for supplier identity and ensures that:

- ✅ Every supplier progresses through a controlled lifecycle: `PENDING → UNDER_REVIEW → APPROVED / REJECTED / SUSPENDED`
- ✅ Compliance documents are verified and expiry dates are tracked
- ✅ Banking information is securely encrypted and stored
- ✅ Category capabilities are mapped per supplier
- ✅ Eligibility checks are available in real-time for downstream services

### Key Responsibilities

| Responsibility | Description |
|---|---|
| **Supplier Registration** | Accept new supplier registrations with company details and primary contact information |
| **Document Management** | Upload, verify, and track compliance documents (tax certificates, insurance, ISO certifications, etc.) |
| **Compliance Verification** | Compliance officers review and approve/reject documents; track expiry dates |
| **Banking Information** | Securely store encrypted banking details for payment processing |
| **Category Mapping** | Link suppliers to procurement categories (UNSPSC or internal taxonomy) |
| **Lifecycle Management** | Transition suppliers through status states with full audit trail |
| **Eligibility API** | Provide real-time eligibility checks for the Sourcing Event Service |
| **Audit Trail** | Maintain immutable log of all actions with correlation IDs for distributed tracing |

---

## Supplier Lifecycle State Machine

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

### State Definitions

| State | Description | Allowed Transitions |
|---|---|---|
| `PENDING` | Supplier registered but has not submitted compliance documents | `UNDER_REVIEW` |
| `UNDER_REVIEW` | Compliance documents submitted and awaiting verification | `APPROVED`, `REJECTED`, `PENDING` (resubmit) |
| `APPROVED` | Supplier verified and eligible to participate in sourcing events | `SUSPENDED` |
| `REJECTED` | Supplier failed verification; cannot participate | None (terminal state in v1) |
| `SUSPENDED` | Previously approved supplier temporarily blocked due to compliance breach | `APPROVED` (after remediation) |

---

## Personas & Role-Based Access

| Persona | JWT Role Claim | Primary Actions in Supplier Master Service |
|---|---|---|
| **Compliance Officer** | `admin` | Approve/block suppliers, verify compliance documents, view all supplier records |
| **Supplier Admin** | `supplier` | Complete own supplier registration, upload documents, view own profile |
| **Procurement Category Manager** | `buyer` | View approved suppliers, search by category, review supplier profiles |
| **Platform SRE** | `admin` | Access health endpoints, metrics, and distributed traces |

### Role-Based Authorization Rules

- `admin` role: Full CRUD access to all supplier records and compliance documents
- `supplier` role: Can only view and update their own supplier profile and documents (scoped by `supplier_id` JWT claim)
- `buyer` role: Read-only access to approved supplier profiles for invitation purposes

> **Note:** Role claims are embedded in the JWT payload as `"roles": ["admin"]`. Each endpoint enforces role authorization as the first gate after token validation. For `supplier` role tokens, the `supplier_id` claim scopes data access to that supplier's records only.

---

## Integration with Sourcing Event Service

The Supplier Master Service provides the **Sourcing Event Service** with:

1. **Real-time eligibility checks** via the `/eligibility` endpoint
2. **Supplier profile data** for audit snapshots at invitation and bid submission time

### Eligibility Check Criteria

A supplier is considered **eligible** when:

- ✅ Status is `APPROVED`
- ✅ All required compliance documents are verified (`is_verified = true`)
- ✅ No compliance documents are expired (`expiry_date` is null or future date)
- ✅ Banking information is on file
- ✅ Not explicitly suspended

If any criterion fails, the eligibility check returns `is_eligible: false` with specific blocking reasons.

### Blocking Reasons

| Blocking Reason | Description |
|---|---|
| `SUPPLIER_NOT_APPROVED` | Status is not `APPROVED` |
| `EXPIRED_COMPLIANCE_DOCUMENT` | One or more documents past expiry date |
| `UNVERIFIED_COMPLIANCE_DOCUMENT` | Required docs not yet verified |
| `MISSING_BANKING_INFO` | No banking record on file |
| `SUSPENDED` | Explicitly suspended by compliance officer |

For detailed integration flows, see [02-architecture.md](02-architecture.md).

---

*End of Introduction Document*
