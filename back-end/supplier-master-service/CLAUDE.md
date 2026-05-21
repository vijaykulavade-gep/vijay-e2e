# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Supplier Master Service — a Node.js/Express REST microservice that manages the complete supplier lifecycle (registration → compliance → approval) in a procurement platform. It is the single source of truth for supplier identity and sourcing eligibility.

**This project is currently specification-only.** All source code must be implemented from the `specs/` documents.

## Technology Stack

- **Runtime:** Node.js 18+ LTS
- **Framework:** Express.js
- **Database:** SQL Server (via `mssql` package)
- **Auth:** JWT (RS256 — asymmetric key verification)
- **Encryption:** AES-256-CBC for banking data
- **Testing:** Jest + Supertest
- **Migrations:** Flyway SQL files

## Build & Run Commands

```bash
npm ci                        # Install dependencies
npm run dev                   # Start dev server with nodemon
npm run build                 # Compile TypeScript
npm start                     # Production start

npm test                      # Unit tests
npm run test:integration      # Integration tests (requires DB)
npm run test -- --testPathPattern=suppliers  # Run a single test file

npm run migrate               # Apply Flyway migrations
npm run lint                  # ESLint
```

## Architecture

Layered architecture with strict separation:

```
src/
├── server.ts              # Express app bootstrap, middleware registration
├── config/config.ts       # All env var loading and validation
├── routes/                # Express router definitions only
├── controllers/           # HTTP layer: parse request, call service, send response
├── services/              # Business logic: eligibility, compliance, status transitions
├── models/                # DB query functions (no ORM — raw parameterized SQL via mssql)
├── middleware/            # auth.ts (JWT), authorization.ts (RBAC), errorHandler.ts
├── utils/                 # encryption.ts, logger.ts, validators.ts
└── database/
    ├── connection.ts      # mssql connection pool singleton
    └── migrations/        # Flyway SQL files (V001__*, V002__*, ...)
```

## Key Business Logic

### Supplier Status State Machine

Transitions are strictly enforced in `services/supplierService.ts`:

```
PENDING → UNDER_REVIEW → APPROVED
                       → REJECTED
         APPROVED      → SUSPENDED → APPROVED
```

The `PATCH /api/v1/suppliers/{id}/status` endpoint validates allowed transitions before persisting.

### Eligibility Check (`GET /api/v1/suppliers/{id}/eligibility`)

Called synchronously by the Sourcing Event Service. Requires **dual authentication**: standard JWT + `X-Internal-Api-Key` header. Returns eligibility with reasons. Logic (all must pass):
1. `status === 'APPROVED'`
2. No compliance documents expired
3. Has ≥1 active category mapping
4. Banking info present and encrypted

### Banking Data Encryption

All banking fields (`account_number`, `routing_number`, `iban`, `swift_bic`) are encrypted with AES-256-CBC before DB write. The `BANKING_ENCRYPTION_KEY` env var (32-byte hex) is the only key — never log or expose it.

## Database Schema

All tables are in the `supplier_db` schema. Key tables:

| Table | Notes |
|---|---|
| `suppliers` | `tax_id` is UNIQUE, `status` is indexed |
| `supplier_compliance_documents` | `expiry_date` indexed for expiry queries |
| `supplier_categories` | One `is_primary = 1` per supplier |
| `supplier_banking_info` | One row per supplier (UNIQUE on supplier_id), all fields encrypted |
| `supplier_audit_log` | Append-only; never update or delete rows |

Use `UNIQUEIDENTIFIER` PKs and `DATETIME2` timestamps in UTC for all tables. See `specs/03-data-model.md` for full DDL.

## Authentication & Authorization

Middleware execution order: `auth.ts` (validates JWT) → `authorization.ts` (checks role for route).

**Roles:** `admin` (full access), `supplier` (own profile only), `buyer` (read-only approved suppliers).

JWT claims to extract: `sub` (user ID), `roles` (array), `tenantId`.

Skip auth only for: `GET /health/live`, `GET /health/ready`, `GET /docs`, `GET /openapi.json`.

## Required Environment Variables

```
DATABASE_URL=mssql://user:pass@host:1433/supplier_db
JWT_PUBLIC_KEY=-----BEGIN PUBLIC KEY-----\n...
JWT_ISSUER=https://auth.procurement.internal
INTERNAL_API_KEY=<64-char-random-secret>
BANKING_ENCRYPTION_KEY=<32-byte-hex-string>
PORT=3000
NODE_ENV=development
LOG_LEVEL=INFO
CORS_ALLOWED_ORIGINS=http://localhost:4200
```

## Logging & Observability

- **Structured JSON logging** to stdout using Pino. Always include: `correlation_id`, `user_id`, `action`, `duration_ms`.
- Propagate `X-Correlation-ID` header (UUID) from incoming requests through all log entries and DB audit rows.
- **Never log:** JWT tokens, `BANKING_ENCRYPTION_KEY`, decrypted account numbers, full SQL parameters.
- Prometheus metrics exposed at `GET /metrics` (internal only, not behind JWT).

## Rate Limiting

Apply via `express-rate-limit` middleware per route group:
- Supplier registration: 10 req/min per IP
- Document upload: 20 req/min per supplier token
- General endpoints: 100 req/min per token
- Eligibility: 500 req/min (service-to-service pool)

## API Contract

Full OpenAPI 3.0 spec is in `specs/04-api-endpoints.md`. All responses use:
- Success: `{ data: ..., meta: { correlation_id, timestamp } }`
- Error: `{ error: { code, message, details[] }, meta: { correlation_id } }`
- Pagination: `{ data: [], pagination: { page, limit, total, total_pages } }`

## Specifications

All implementation details are in `specs/`:
- `01-introduction.md` — Business context, personas, state machine
- `02-architecture.md` — Inter-service communication, eligibility logic
- `03-data-model.md` — Full DDL, relationships, indexing strategy
- `04-api-endpoints.md` — Complete REST API with request/response schemas
- `05-security.md` — JWT, RBAC, encryption, PII handling
- `06-operations.md` — Deployment, scaling, monitoring, disaster recovery
