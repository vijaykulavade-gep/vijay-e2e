# Supplier Master Service — Phased Implementation Plan

> **Language:** TypeScript (Node.js 18+ LTS)  
> **Framework:** Express.js  
> **Database:** SQL Server via `mssql` (raw parameterized SQL, no ORM)  
> **Auth:** JWT RS256 + Internal API Key  
> **Spec Sources:** `specs/01` through `specs/06`  
> **Last Updated:** 2026-05-16

---

## Overview

The implementation is split into **8 phases**, each independently deliverable and testable. Each phase builds on the previous. No phase requires changes to a prior phase's public interfaces.

| Phase | Name | Deliverable | Depends On |
|---|---|---|---|
| 1 | Project Scaffold | Compilable empty skeleton | — |
| 2 | Core Infrastructure | Config, logger, encryption, DB pool, errors | Phase 1 |
| 3 | Database Schema | Flyway migration SQL + all model query functions | Phase 2 |
| 4 | Security Middleware | JWT auth, RBAC, correlation ID, error handler | Phase 2 |
| 5 | Business Logic | All service-layer files with state machine | Phase 3 + 4 |
| 6 | HTTP Layer | All controllers + routes + rate limiting | Phase 5 |
| 7 | Server Bootstrap | `server.ts`, Prometheus metrics, Swagger docs, health | Phase 6 |
| 8 | Testing | Jest unit tests for services + integration tests | Phase 7 |

---

## Phase 1 — Project Scaffold

**Goal:** A compilable, runnable TypeScript skeleton with the correct folder structure, no business logic yet.

### Files to Create

| File | Purpose |
|---|---|
| `package.json` | All runtime + dev dependencies, npm scripts |
| `tsconfig.json` | TypeScript config (target ES2020, strict mode, outDir: dist) |
| `.env.example` | All required + optional env var templates with comments |
| `nodemon.json` | Nodemon config to watch `src/**/*.ts` via `ts-node` |
| `.eslintrc.json` | ESLint rules with `@typescript-eslint` parser |
| `.gitignore` | Ignore `node_modules`, `dist`, `.env` |

### Key npm Scripts

```bash
npm run dev      # nodemon → ts-node src/server.ts
npm run build    # tsc → dist/
npm start        # node dist/server.js
npm test         # jest (unit only)
npm run lint     # eslint src/**/*.ts
npm run migrate  # flyway migrate
```

### Dependencies

**Runtime:**
`express`, `mssql`, `jsonwebtoken`, `express-rate-limit`, `pino`, `pino-http`, `prom-client`, `swagger-ui-express`, `uuid`, `cors`

**Dev:**
`typescript`, `ts-node`, `nodemon`, `jest`, `ts-jest`, `supertest`, `eslint`, `@typescript-eslint/*`, all `@types/*`

### Folder Structure Created

```
src/
├── config/
├── controllers/
├── database/
│   └── migrations/
├── middleware/
├── models/
├── routes/
├── services/
└── utils/
```

### Exit Criteria
- `npm run build` succeeds with zero TypeScript errors on empty skeleton files.

---

## Phase 2 — Core Infrastructure

**Goal:** All shared, cross-cutting utilities in place. Every subsequent phase imports from here.

### Files to Create

| File | Responsibility |
|---|---|
| `src/config/config.ts` | Load + validate all env vars on startup; throw if any required var is missing |
| `src/utils/logger.ts` | Pino logger singleton; JSON output; includes `service`, `correlation_id` fields |
| `src/utils/encryption.ts` | `encrypt(text)` and `decrypt(ciphertext)` using AES-256-CBC; IV stored as `${iv_hex}:${cipher_hex}` |
| `src/utils/errors.ts` | Custom error classes: `AppError`, `NotFoundError`, `ConflictError`, `ForbiddenError`, `UnprocessableError`, `UnauthorizedError` |
| `src/database/connection.ts` | `mssql` connection pool singleton; exported `getPool()` function; connects once on first call |

### Config Validation Logic

On startup, `config.ts` throws immediately if any of these are absent:
- `DATABASE_URL`
- `JWT_PUBLIC_KEY`
- `JWT_ISSUER`
- `INTERNAL_API_KEY`
- `BANKING_ENCRYPTION_KEY`

### Encryption Contract

```
encrypt("123456789")  →  "a1b2c3...16hex...:deadbeef...ciphertext..."
decrypt("a1b2...16hex...:deadbeef...")  →  "123456789"
```

### Exit Criteria
- `config.ts` throws on missing env vars (verifiable via unit test).
- `encrypt → decrypt` round-trip returns original value.
- DB pool connects successfully against a local SQL Server instance.

---

## Phase 3 — Database Schema & Models

**Goal:** Full database schema created via Flyway migration; all model files expose typed query functions.

### Migration File

| File | Contents |
|---|---|
| `src/database/migrations/V001__initial_schema.sql` | CREATE TABLE for all 5 tables + all secondary indexes from `specs/03-data-model.md` |

### Tables Created by Migration

1. `suppliers` — core supplier records
2. `supplier_compliance_documents` — uploaded documents
3. `supplier_categories` — category mappings (one `is_primary = 1` per supplier)
4. `supplier_banking_info` — encrypted banking fields (UNIQUE on `supplier_id`)
5. `supplier_audit_log` — append-only audit trail

All PKs use `UNIQUEIDENTIFIER DEFAULT NEWID()`. All timestamps use `DATETIME2` in UTC.

### Model Files

Each model file contains only typed query functions — no business logic, no service calls.

| File | Exported Functions |
|---|---|
| `src/models/supplierModel.ts` | `createSupplier`, `getSupplierById`, `listSuppliers`, `updateSupplier`, `updateSupplierStatus`, `getSupplierByTaxId`, `getSupplierByEmail` |
| `src/models/documentModel.ts` | `createDocument`, `getDocumentsBySupplier`, `getDocumentById`, `verifyDocument` |
| `src/models/categoryModel.ts` | `addCategory`, `getCategoriesBySupplier`, `getCategoryByMappingId`, `removeCategory`, `getPrimaryCategory`, `clearPrimaryCategory` |
| `src/models/bankingModel.ts` | `upsertBankingInfo`, `getBankingInfoBySupplier` |
| `src/models/auditModel.ts` | `appendAuditLog` |

### Model Type Definitions

Each model file also exports TypeScript interfaces for the DB row shape:
- `SupplierRow`, `DocumentRow`, `CategoryRow`, `BankingRow`, `AuditRow`

### Exit Criteria
- Running `flyway migrate` against a clean SQL Server creates all 5 tables and all indexes with no errors.
- Each model function executes its query and returns typed results.

---

## Phase 4 — Security Middleware

**Goal:** All Express middleware in place. Auth and authorization enforced before any request reaches a controller.

### Files to Create

| File | Responsibility |
|---|---|
| `src/middleware/correlationId.ts` | Extract `X-Correlation-ID` header (or generate UUID v4); attach to `req` and response header |
| `src/middleware/auth.ts` | Validate JWT: presence → RS256 signature → expiry → issuer; attach `req.user` (sub, roles, supplier_id, tenantId) |
| `src/middleware/authorization.ts` | `requireRoles(...roles)` factory; supplier scope check `requireOwnSupplier()`; dual-auth `requireInternalApiKey()` for eligibility |
| `src/middleware/errorHandler.ts` | Global Express error handler; maps `AppError` subclasses to HTTP codes; always returns `{ error: { code, message, details[], correlation_id, timestamp } }` |

### Auth Middleware Flow

```
Request
  → correlationId (attach/generate)
  → auth.ts (validate JWT → populate req.user)
  → authorization.ts (check role/scope)
  → controller
```

### JWT `req.user` Shape

```typescript
interface JwtUser {
  sub: string;          // user UUID
  roles: string[];
  supplier_id: string | null;
  tenantId?: string;
  email: string;
}
```

### Error Handler Response Shape

```json
{
  "error": {
    "code": "INVALID_STATUS_TRANSITION",
    "message": "Transition from APPROVED to PENDING is not allowed.",
    "details": [],
    "correlation_id": "abc-123",
    "timestamp": "2026-05-16T10:00:00Z"
  }
}
```

### Exit Criteria
- Request with missing JWT → `401 MISSING_TOKEN`
- Request with expired JWT → `401 TOKEN_EXPIRED`
- Request with valid JWT but wrong role → `403 INSUFFICIENT_PRIVILEGES`
- Supplier role token accessing another supplier's resource → `403 UNAUTHORIZED_ACCESS`
- Eligibility call without `X-Internal-Api-Key` → `403 Forbidden`

---

## Phase 5 — Business Logic (Services)

**Goal:** All business rules live here. Services call models; controllers will call services. No HTTP objects in services.

### Files to Create

| File | Key Responsibilities |
|---|---|
| `src/services/supplierService.ts` | Registration (duplicate check), get, list (paginated), partial update, **status state machine enforcement** |
| `src/services/documentService.ts` | Upload document record, list documents, verify document (immutable once verified) |
| `src/services/categoryService.ts` | Add category (enforce single primary via DB transaction), list, remove; prevent removing only primary |
| `src/services/bankingService.ts` | Upsert banking info with field-level encryption; masked GET response |
| `src/services/eligibilityService.ts` | Run all 5 eligibility criteria; collect blocking reasons; return structured response |

### State Machine — Enforced in `supplierService.ts`

```
ALLOWED_TRANSITIONS = {
  PENDING:       ['UNDER_REVIEW'],
  UNDER_REVIEW:  ['APPROVED', 'REJECTED', 'PENDING'],
  APPROVED:      ['SUSPENDED'],
  SUSPENDED:     ['APPROVED'],
  REJECTED:      []   // terminal
}
```

Any attempt outside this map → throws `UnprocessableError('INVALID_STATUS_TRANSITION')`.

### Eligibility Criteria — `eligibilityService.ts`

Evaluated in order; all blocking reasons collected before returning:

1. `supplier.status !== 'APPROVED'` → push `SUPPLIER_NOT_APPROVED`
2. `supplier.status === 'SUSPENDED'` → push `SUSPENDED`
3. Any document with `is_verified = false` → push `UNVERIFIED_COMPLIANCE_DOCUMENT`
4. Any document with `expiry_date < today` → push `EXPIRED_COMPLIANCE_DOCUMENT`
5. No banking record found → push `MISSING_BANKING_INFO`

Response always `200 OK` with `is_eligible: (blockingReasons.length === 0)`.

### Audit Logging

Every state-changing service method appends to `supplier_audit_log` as the last step of its DB transaction:

| Service Action | Audit Action String |
|---|---|
| Register supplier | `SUPPLIER_REGISTERED` |
| Status transition | `STATUS_CHANGED` |
| Document uploaded | `DOCUMENT_UPLOADED` |
| Document verified | `DOCUMENT_VERIFIED` |
| Category added | `CATEGORY_ADDED` |
| Category removed | `CATEGORY_REMOVED` |
| Banking info saved | `BANKING_INFO_ADDED` |
| Eligibility checked | `ELIGIBILITY_CHECKED` |

### Exit Criteria
- Invalid status transition throws correctly for every disallowed pair.
- Eligibility returns all applicable blocking reasons in a single call (not short-circuit).
- Banking fields are never stored as plaintext; decrypt round-trip works.

---

## Phase 6 — HTTP Layer (Controllers + Routes)

**Goal:** All REST endpoints wired up, request validation applied, rate limiting configured per route group.

### Controllers

Each controller: parses request → calls service → sends response. No business logic.

| File | Endpoints Handled |
|---|---|
| `src/controllers/supplierController.ts` | POST `/suppliers`, GET `/suppliers`, GET `/suppliers/:id`, PATCH `/suppliers/:id`, PATCH `/suppliers/:id/status` |
| `src/controllers/documentController.ts` | POST `/suppliers/:id/documents`, GET `/suppliers/:id/documents`, PATCH `/suppliers/:id/documents/:docId/verify` |
| `src/controllers/categoryController.ts` | POST `/suppliers/:id/categories`, GET `/suppliers/:id/categories`, DELETE `/suppliers/:id/categories/:mappingId` |
| `src/controllers/bankingController.ts` | POST `/suppliers/:id/banking`, GET `/suppliers/:id/banking` |
| `src/controllers/eligibilityController.ts` | GET `/suppliers/:id/eligibility` |
| `src/controllers/healthController.ts` | GET `/health/live`, GET `/health/ready` |

### Routes

| File | Mounts At | Middleware Applied |
|---|---|---|
| `src/routes/supplierRoutes.ts` | `/api/v1/suppliers` | auth, authorization per method |
| `src/routes/documentRoutes.ts` | `/api/v1/suppliers/:id/documents` | auth, authorization |
| `src/routes/categoryRoutes.ts` | `/api/v1/suppliers/:id/categories` | auth, authorization |
| `src/routes/bankingRoutes.ts` | `/api/v1/suppliers/:id/banking` | auth, authorization |
| `src/routes/eligibilityRoutes.ts` | `/api/v1/suppliers/:id/eligibility` | auth, requireInternalApiKey |
| `src/routes/healthRoutes.ts` | `/health` | none |

### Rate Limiting (via `express-rate-limit`)

| Route Group | Limit | Window | Key |
|---|---|---|---|
| `POST /suppliers` | 10 req | 1 min | IP |
| `POST /suppliers/:id/documents` | 20 req | 1 min | JWT `sub` |
| All other `/api/v1/*` | 100 req | 1 min | JWT `sub` |
| `/api/v1/*/eligibility` | 500 req | 1 min | IP (service pool) |
| `/health/*`, `/metrics` | unlimited | — | — |

### Request Validation

Input fields validated in controllers before calling services:

- `POST /suppliers`: `legal_name`, `tax_id`, `country_of_registration`, `primary_contact_email`, `primary_contact_name` required
- `PATCH /suppliers/:id/status`: `new_status` required, must be a valid status enum value
- `POST /suppliers/:id/documents`: `document_type` must be one of the 5 allowed values
- `POST /suppliers/:id/banking`: `bank_name`, `account_number`, `routing_number`, `currency` required

### Response Envelopes

**Success:**
```json
{ "data": ..., "meta": { "correlation_id": "...", "timestamp": "..." } }
```

**Paginated:**
```json
{ "data": [...], "pagination": { "page": 1, "limit": 20, "total": 156, "total_pages": 8 }, "meta": {...} }
```

**Error:** (handled by `errorHandler.ts`, not controllers)
```json
{ "error": { "code": "...", "message": "...", "details": [] }, "meta": { "correlation_id": "...", "timestamp": "..." } }
```

### Exit Criteria
- All 14 endpoints return correct status codes and response shapes.
- Rate limit headers (`X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`) present on all rate-limited routes.
- `429 Too Many Requests` returned on breach.

---

## Phase 7 — Server Bootstrap & Observability

**Goal:** The service starts as a single binary, exposes Prometheus metrics, serves Swagger docs, and is container-ready.

### Files to Create / Complete

| File | Responsibility |
|---|---|
| `src/server.ts` | Express app creation; mount all middleware and routers; start HTTP server; handle `SIGTERM` gracefully |
| `src/utils/metrics.ts` | `prom-client` registry; define all 6 Prometheus metrics; expose via `GET /metrics` (no auth) |

### Middleware Mount Order in `server.ts`

```
1. pino-http (request logging)
2. cors (CORS_ALLOWED_ORIGINS)
3. express.json()
4. correlationId
5. /health   → healthRoutes (no auth)
6. /metrics  → Prometheus text (no auth)
7. /docs     → Swagger UI (no auth)
8. /openapi.json → raw spec (no auth)
9. /api/v1/* → all authenticated routes
10. errorHandler (global, last)
```

### Prometheus Metrics Defined

| Metric | Type | Labels |
|---|---|---|
| `http_requests_total` | Counter | `method`, `path`, `status_code` |
| `http_request_duration_seconds` | Histogram | `method`, `path` |
| `eligibility_checks_total` | Counter | `is_eligible` |
| `eligibility_check_duration_seconds` | Histogram | — |
| `suppliers_by_status` | Gauge | `status` |
| `compliance_documents_expiring_soon` | Gauge | — |

### Graceful Shutdown

On `SIGTERM`:
1. Stop accepting new connections
2. Wait for in-flight requests to complete (30s max)
3. Close mssql connection pool
4. Exit process with code 0

### OpenAPI Spec

A static `openapi.json` derived from `specs/04-api-endpoints.md` served at `GET /openapi.json`. Swagger UI mounted at `GET /docs`.

### Dockerfile

```dockerfile
FROM node:18-alpine
WORKDIR /app
COPY package*.json ./
RUN npm ci --production
COPY dist/ ./dist/
EXPOSE 3000
CMD ["node", "dist/server.js"]
```

### Exit Criteria
- `npm run dev` starts without errors.
- `GET /health/live` → 200 `{ status: "alive" }`
- `GET /health/ready` → 200 when DB is up, 503 when DB is down.
- `GET /metrics` → Prometheus text format.
- `GET /docs` → Swagger UI renders.
- `SIGTERM` shuts down cleanly (exits 0).

---

## Phase 8 — Testing

**Goal:** Unit tests for all service-layer business logic. Integration tests for critical API paths.

### Unit Tests (Jest, no DB)

| Test File | What Is Tested |
|---|---|
| `tests/unit/services/supplierService.test.ts` | State machine — all valid + invalid transition combinations |
| `tests/unit/services/eligibilityService.test.ts` | All 5 blocking reason combinations (each individually + multiple at once) |
| `tests/unit/utils/encryption.test.ts` | Encrypt→decrypt round-trip; different IV each call; tampered ciphertext throws |
| `tests/unit/middleware/auth.test.ts` | Missing token, expired token, wrong issuer, insufficient role |

### Integration Tests (Jest + Supertest, requires real DB)

| Test File | What Is Tested |
|---|---|
| `tests/integration/suppliers.test.ts` | Full CRUD lifecycle: register → status transitions → reject duplicate tax_id |
| `tests/integration/documents.test.ts` | Upload → list → verify; verify is immutable |
| `tests/integration/eligibility.test.ts` | All blocking reason scenarios via real DB state |

### Exit Criteria
- All unit tests pass with no DB connection required.
- Integration tests pass against a local SQL Server instance seeded by V001 migration.
- Coverage ≥ 80% for `src/services/**` and `src/utils/**`.

---

## Dependency Graph

```
Phase 1 (Scaffold)
  └─► Phase 2 (Infrastructure)
        └─► Phase 3 (DB Schema + Models)
        └─► Phase 4 (Security Middleware)
              └─► Phase 5 (Services)  ◄── also needs Phase 3
                    └─► Phase 6 (HTTP Layer)
                          └─► Phase 7 (Server Bootstrap)
                                └─► Phase 8 (Testing)
```

---

## Key Decisions Locked In

| Decision | Choice | Reason |
|---|---|---|
| Language | TypeScript (strict mode) | Type safety across 30+ files |
| DB access | Raw `mssql` parameterized queries | Per spec; no ORM |
| Banking endpoint | Separate `POST/GET /suppliers/:id/banking` | Matches 1:1 table; cleaner separation |
| Eligibility blocking | Status + docs (verified + expiry) + banking | Per spec pseudo-code in `02-architecture.md` |
| Categories in eligibility | Returned but NOT a blocking criterion | Spec pseudo-code does not include a blocking reason for missing categories |
| JWT algorithm | RS256 (asymmetric) | `JWT_PUBLIC_KEY` env var; no shared secret |
| IV storage | `${iv_hex}:${cipher_hex}` in same column | Per encryption example in `03-data-model.md` |
| Correlation ID | Header `X-Correlation-ID`; auto-generated if absent | Required for distributed tracing with Sourcing Event Service |

---

*End of Phased Implementation Plan*
