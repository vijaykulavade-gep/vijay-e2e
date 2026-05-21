# Sourcing Event Service — Introduction

> **Service:** Sourcing Event Service (Service B)  
> **Technology Stack:** Python / FastAPI  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [Business Context & Goals](#business-context--goals)
2. [Service Responsibilities](#service-responsibilities)
3. [Event Lifecycle State Machine](#event-lifecycle-state-machine)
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

The Sourcing Event Service is responsible for:

1. Creating sourcing events and managing their complete lifecycle
2. Inviting only onboarded, compliant suppliers to participate (validated against Supplier Master Service)
3. Accepting and managing bid submissions from invited suppliers
4. Recording award decisions linked to auditable supplier profiles
5. Maintaining a complete audit trail of all event-related actions

---

## Service Responsibilities

The Sourcing Event Service owns the full lifecycle of a **sourcing event** and ensures that:

- ✅ Events progress through a controlled state machine: `DRAFT → PUBLISHED → BIDDING_OPEN → BIDDING_CLOSED → AWARDED / CANCELLED`
- ✅ Only **eligible suppliers** are invited — validated in real time against the Supplier Master Service before sending invitations
- ✅ Bid submissions are accepted only from invited, eligible suppliers
- ✅ Award decisions are linked to an auditable supplier profile
- ✅ No state transition involving a supplier occurs without a successful eligibility check

### Key Responsibilities

| Responsibility | Description |
|---|---|
| **Event Lifecycle Management** | Create, publish, open/close bidding windows, award or cancel events |
| **Supplier Eligibility Enforcement** | Real-time validation against Supplier Master Service at invitation and bid submission gates |
| **Invitation Management** | Send invitations to eligible suppliers and track their responses |
| **Bid Management** | Accept, update, withdraw bids during the bidding window |
| **Award Recording** | Link winning bids to supplier profiles and record award rationale |
| **Audit Trail** | Maintain immutable log of all actions with correlation IDs for distributed tracing |

---

## Event Lifecycle State Machine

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

### State Definitions

| State | Description | Allowed Transitions |
|---|---|---|
| `DRAFT` | Event created but not visible to suppliers. Metadata can be edited. | `PUBLISHED`, `CANCELLED` |
| `PUBLISHED` | Event visible to invited suppliers. Invitations can be sent. Bidding not yet open. | `BIDDING_OPEN`, `CANCELLED` |
| `BIDDING_OPEN` | Suppliers can submit and update bids within the bidding window. | `BIDDING_CLOSED` |
| `BIDDING_CLOSED` | Bidding deadline passed. Bids locked for evaluation. | `AWARDED`, `CANCELLED` |
| `AWARDED` | Winner selected and award recorded. Terminal state. | None |
| `CANCELLED` | Event cancelled by buyer. Terminal state. | None |

---

## Personas & Role-Based Access

| Persona | JWT Role Claim | Primary Actions in Sourcing Event Service |
|---|---|---|
| **Procurement Category Manager** | `buyer` | Create events, invite suppliers, review bids, award events, cancel events |
| **Supplier Admin** | `supplier` | View invited events, accept/decline invitations, submit bids, update own bids, withdraw bids |
| **Compliance Officer** | `admin` | View all events, access full audit trails, monitor compliance snapshots |
| **Platform SRE** | `admin` | Access health endpoints, metrics, and distributed traces |

### Role-Based Authorization Rules

- `buyer` role: Full CRUD access to events they create; read access to all events
- `supplier` role: Read access only to events where they are invited; can submit/update/withdraw only their own bids
- `admin` role: Full read access across all events and audit logs

> **Note:** Role claims are embedded in the JWT payload as `"roles": ["buyer"]`. Each endpoint enforces role authorization as the first gate after token validation. For `supplier` role tokens, the `supplier_id` claim scopes data access to that supplier's records only.

---

## Integration with Supplier Master Service

The Sourcing Event Service depends on the **Supplier Master Service** to:

1. **Validate supplier eligibility** before sending invitations
2. **Re-validate eligibility** before accepting bid submissions
3. **Retrieve supplier profile data** for audit snapshots

All supplier-related state transitions in the Sourcing Event Service are gated by real-time eligibility checks against the Supplier Master Service. This ensures that:

- Invitations are sent only to suppliers meeting all compliance and verification requirements
- Bids are accepted only from suppliers who remain eligible at submission time
- Award decisions reference verified, auditable supplier profiles

For detailed integration flows, see [02-architecture.md](02-architecture.md).

---

*End of Introduction Document*
