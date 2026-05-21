# Supplier Master Service — Operations

> **Service:** Supplier Master Service (Service A)  
> **Technology Stack:** Node.js  
> **Document Version:** 1.0  
> **Last Updated:** May 2026

---

## Table of Contents

1. [Deployment Strategy](#deployment-strategy)
2. [Environment Configuration](#environment-configuration)
3. [Health Checks](#health-checks)
4. [Observability](#observability)
5. [Database Management](#database-management)
6. [Scaling Strategy](#scaling-strategy)
7. [Disaster Recovery](#disaster-recovery)

---

## Deployment Strategy

### Target Infrastructure

| Component | Technology | Notes |
|---|---|---|
| **Application Runtime** | Node.js (LTS) | Containerized via Docker |
| **Container Orchestration** | Kubernetes (or Docker Compose for local/dev) | Health probes map to `/health/live` and `/health/ready` |
| **Database** | SQL Server Express | Separate `supplier_db` schema; single instance acceptable for non-prod |
| **Secrets Management** | Environment variables / Vault (prod) | API keys, DB credentials, JWT secrets, encryption keys never hardcoded |
| **TLS Termination** | API Gateway / Ingress controller | Services communicate over internal network (HTTP acceptable intra-cluster) |

### Containerization

**Dockerfile Example:**

```dockerfile
FROM node:18-alpine

WORKDIR /app

COPY package*.json ./
RUN npm ci --production

COPY . .

EXPOSE 3000

CMD ["node", "server.js"]
```

**Image Tagging Strategy:**

- `latest` — Latest stable build from `main` branch
- `v1.2.3` — Semantic versioned releases
- `dev` — Development builds from `develop` branch

### Deployment Environments

| Environment | Purpose | Notes |
|---|---|---|
| `local` | Developer workstation | Docker Compose; mock services available |
| `dev` | Integration testing | Both services deployed; shared dev DB schemas |
| `staging` | Pre-production validation | Production-like data (anonymized); full observability stack |
| `production` | Live traffic | HA configuration; read replicas for reporting queries |

---

## Environment Configuration

### Required Environment Variables

| Variable | Description | Example Value |
|---|---|---|
| `DATABASE_URL` | Connection string to `supplier_db` | `mssql://user:pass@host:1433/supplier_db` |
| `JWT_PUBLIC_KEY` | Public key for JWT signature validation | `-----BEGIN PUBLIC KEY-----\n...` |
| `JWT_ISSUER` | Expected JWT issuer claim | `https://auth.procurement.internal` |
| `INTERNAL_API_KEY` | Secret key for eligibility endpoint authentication | `abc123xyz...` (64 characters) |
| `BANKING_ENCRYPTION_KEY` | AES-256 key for banking data encryption | 64-character hex string (32 bytes) |
| `LOG_LEVEL` | Logging verbosity | `INFO`, `DEBUG`, `WARNING` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of allowed CORS origins | `https://buyer.procurement.internal,https://suppliers.procurement.com` |
| `RATE_LIMIT_ENABLED` | Enable rate limiting | `true`, `false` |
| `RATE_LIMIT_STORAGE` | Rate limit storage backend | `memory`, `redis` |
| `REDIS_URL` | Redis connection URL (if using Redis for rate limiting) | `redis://localhost:6379/0` |

### Optional Environment Variables

| Variable | Description | Default |
|---|---|---|
| `PORT` | HTTP port to bind | `3000` |
| `NODE_ENV` | Node.js environment mode | `production` |
| `MAX_CONNECTIONS` | Database connection pool size | `10` |
| `REQUEST_TIMEOUT` | HTTP request timeout (seconds) | `30` |
| `ENABLE_METRICS` | Enable Prometheus metrics endpoint | `true` |
| `DOCUMENT_URL_TTL` | Pre-signed document URL TTL (seconds) | `900` (15 minutes) |

### Configuration Validation

On startup, the service validates that all required environment variables are present:

```javascript
// Pseudo-code for config validation
const requiredVars = [
  'DATABASE_URL',
  'JWT_PUBLIC_KEY',
  'JWT_ISSUER',
  'INTERNAL_API_KEY',
  'BANKING_ENCRYPTION_KEY'
];

for (const varName of requiredVars) {
  if (!process.env[varName]) {
    throw new Error(`Missing required environment variable: ${varName}`);
  }
}
```

---

## Health Checks

### Liveness Probe

**Endpoint:** `GET /health/live`  
**Purpose:** Verify the service process is running and the event loop is responsive

**Success Response:** `200 OK`

```json
{
  "status": "alive",
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Failure Scenarios:**

- Process crashed or event loop blocked → No response (Kubernetes restarts pod)

**Kubernetes Configuration:**

```yaml
livenessProbe:
  httpGet:
    path: /health/live
    port: 3000
  initialDelaySeconds: 10
  periodSeconds: 10
  timeoutSeconds: 2
  failureThreshold: 3
```

---

### Readiness Probe

**Endpoint:** `GET /health/ready`  
**Purpose:** Verify the service can accept traffic (database connected)

**Success Response:** `200 OK`

```json
{
  "status": "ready",
  "checks": {
    "database": "ok"
  },
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Failure Response:** `503 Service Unavailable`

```json
{
  "status": "not_ready",
  "checks": {
    "database": "error"
  },
  "errors": {
    "database": "Connection timeout after 3s"
  },
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Readiness Check Details:**

1. **Database Connection:** Executes `SELECT 1` query against `supplier_db`

**Kubernetes Configuration:**

```yaml
readinessProbe:
  httpGet:
    path: /health/ready
    port: 3000
  initialDelaySeconds: 15
  periodSeconds: 5
  timeoutSeconds: 3
  failureThreshold: 3
```

---

## Observability

### Structured Logging

All logs are emitted as **JSON** to `stdout` for aggregation by log collectors (Fluentd, Logstash, etc.)

**Log Schema:**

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
  "duration_ms": 124,
  "status_code": 201
}
```

**Key Fields:**

| Field | Description |
|---|---|
| `timestamp` | ISO 8601 UTC timestamp |
| `level` | Log level (`debug`, `info`, `warning`, `error`, `critical`) |
| `service` | Always `supplier-master-service` |
| `correlation_id` | Distributed trace ID (propagated via `X-Correlation-ID` header) |
| `user_id` | User UUID from JWT `sub` claim |
| `action` | High-level action (e.g., `DOCUMENT_UPLOADED`, `STATUS_CHANGED`) |
| `duration_ms` | Request duration in milliseconds |
| `status_code` | HTTP response status code |

### Metrics (Prometheus)

**Metrics Endpoint:** `GET /metrics`

**Key Metrics:**

| Metric Name | Type | Description |
|---|---|---|
| `http_requests_total` | Counter | Total HTTP requests, labeled by `method`, `path`, `status_code` |
| `http_request_duration_seconds` | Histogram | Request latency distribution (p50, p95, p99) |
| `eligibility_checks_total` | Counter | Total eligibility checks performed |
| `eligibility_check_duration_seconds` | Histogram | Latency of eligibility check logic |
| `suppliers_by_status` | Gauge | Count of suppliers grouped by status |
| `compliance_documents_expiring_soon` | Gauge | Count of documents expiring within 30 days |

**Example Prometheus Queries:**

```promql
# 95th percentile request latency
histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))

# Eligibility check rate
rate(eligibility_checks_total[5m])

# Suppliers by status
suppliers_by_status
```

### Distributed Tracing (OpenTelemetry)

**Trace Propagation:**

- Every incoming HTTP request extracts or generates a `correlation_id` from the `X-Correlation-ID` header
- This `correlation_id` is propagated to:
  - All database queries
  - All log entries
  - All audit log records
  - Response headers

**Trace Context Format:** W3C Trace Context (`traceparent` header)

**Example Trace Span:**

```json
{
  "trace_id": "abc123xyz",
  "span_id": "span001",
  "parent_span_id": null,
  "operation": "GET /suppliers/{id}/eligibility",
  "duration_ms": 87,
  "tags": {
    "http.method": "GET",
    "http.status_code": 200,
    "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
    "is_eligible": true
  },
  "child_spans": [
    {
      "span_id": "span002",
      "operation": "SELECT from suppliers",
      "duration_ms": 12
    },
    {
      "span_id": "span003",
      "operation": "SELECT from compliance_documents",
      "duration_ms": 18
    }
  ]
}
```

> **Benefit:** An eligibility check can be traced from the Sourcing Event Service through the Supplier Master Service to database queries.

### Alerting Rules

**Recommended Alerts:**

| Alert | Condition | Severity |
|---|---|---|
| High Error Rate | `rate(http_requests_total{status_code=~"5.."}[5m]) > 0.05` | Critical |
| Slow Response Time | `histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m])) > 1.0` | Warning |
| Documents Expiring Soon | `compliance_documents_expiring_soon > 50` | Warning |
| Database Connection Pool Exhausted | `db_connection_pool_active >= db_connection_pool_max` | Critical |
| Service Unavailable | `up{job="supplier-master-service"} == 0` | Critical |

---

## Database Management

### Migration Strategy

- **Tool:** Flyway (SQL migrations) or db-migrate (Node.js migrations)
- **Versioning:** All schema changes tracked in numbered migration files (e.g., `V001__initial_schema.sql`, `V002__add_audit_log.sql`)
- **Deployment:** Migrations applied automatically on container startup (in `dev`) or manually pre-deployment (in `staging`/`production`)

**Example Flyway Migration:**

```sql
-- V001__initial_schema.sql
CREATE TABLE suppliers (
  supplier_id UNIQUEIDENTIFIER PRIMARY KEY DEFAULT NEWID(),
  legal_name NVARCHAR(255) NOT NULL,
  tax_id NVARCHAR(50) NOT NULL UNIQUE,
  status NVARCHAR(20) NOT NULL,
  created_at DATETIME2 NOT NULL DEFAULT GETUTCDATE(),
  updated_at DATETIME2 NOT NULL
);
```

**Migration Execution:**

```bash
# Apply migrations
flyway migrate

# Show migration history
flyway info
```

### Backup Strategy

| Environment | Backup Frequency | Retention Period | Recovery SLA |
|---|---|---|---|
| `dev` | Daily | 7 days | Best effort |
| `staging` | Daily | 14 days | 24 hours |
| `production` | Hourly (incremental), Daily (full) | 30 days | 4 hours |

**Backup Verification:**

- Monthly restore drills in `staging` environment
- Automated backup integrity checks

### Schema Versioning

Current schema version tracked in `flyway_schema_history` table:

```sql
SELECT version, description, installed_on 
FROM flyway_schema_history 
ORDER BY installed_rank DESC 
LIMIT 1;
```

---

## Scaling Strategy

### Horizontal Scaling

The Supplier Master Service is **stateless** and can be horizontally scaled:

- **Pod Autoscaling:** HorizontalPodAutoscaler (HPA) based on CPU (target: 70%) and memory (target: 80%)
- **Load Balancing:** Kubernetes Service distributes traffic across replicas
- **Session Affinity:** Not required (stateless)

**Kubernetes HPA Configuration:**

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: supplier-master-service
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: supplier-master-service
  minReplicas: 2
  maxReplicas: 10
  metrics:
  - type: Resource
    resource:
      name: cpu
      target:
        type: Utilization
        averageUtilization: 70
  - type: Resource
    resource:
      name: memory
      target:
        type: Utilization
        averageUtilization: 80
```

### Database Scaling

| Scaling Dimension | Strategy |
|---|---|---|
| **Read Scaling** | Read replicas for reporting queries (not implemented in v1) |
| **Write Scaling** | Vertical scaling (increase CPU/RAM); eventual migration to SQL Server Standard |
| **Connection Pooling** | SQL Server connection pooling; pool size tuned per replica count |

**Connection Pool Sizing:**

```
Max Connections = (Number of Service Replicas) × (Connections per Replica)
Recommended: 10 connections per replica
```

### Performance Targets

| Metric | Target | Notes |
|---|---|---|
| **Eligibility Check Latency** | < 300ms p95 | Including all database queries |
| **Supplier Registration Latency** | < 200ms p95 | Local database write |
| **Document Upload Latency** | < 500ms p95 | Including storage URL generation |
| **API Throughput** | 1000 requests/sec | Per replica under load |

### Caching Strategy (Future Enhancement)

Consider caching eligibility responses for 30-60 seconds:

- **Cache Key:** `eligibility:{supplier_id}`
- **TTL:** 30-60 seconds
- **Invalidation:** On supplier status change or document verification
- **Storage:** Redis or in-memory cache

---

## Disaster Recovery

### Failure Scenarios & Recovery

| Scenario | Impact | Recovery Strategy | RTO | RPO |
|---|---|---|---|---|
| **Service Crash** | Requests fail for crashed pod | Kubernetes restarts pod; traffic rerouted | < 1 min | 0 |
| **Database Failure** | All writes fail | Restore from latest backup; replay transaction log | 4 hours | 15 min |
| **Encryption Key Loss** | Cannot decrypt banking info | Restore key from backup vault | 1 hour | 0 |
| **Complete Datacenter Outage** | All traffic fails | Failover to secondary region (if multi-region deployed) | 1 hour | 15 min |

### Graceful Degradation

**Database Degradation:**

- If the database connection pool is exhausted, new requests return `503 Service Unavailable`
- Health checks fail → traffic rerouted to healthy replicas

**Encryption Key Unavailability:**

- If encryption key cannot be retrieved from vault, service fails to start
- Readiness probe fails → no traffic routed until key is available

### Rollback Strategy

**Deployment Rollback:**

- Use Kubernetes rolling update strategy (`maxUnavailable: 1`, `maxSurge: 1`)
- If new deployment fails health checks, Kubernetes automatically stops rollout
- Manual rollback: `kubectl rollout undo deployment/supplier-master-service`

**Database Migration Rollback:**

- Each Flyway migration includes an `UNDO` script for reversibility
- Rollback command: `flyway undo` (rolls back one version)

---

*End of Operations Document*
