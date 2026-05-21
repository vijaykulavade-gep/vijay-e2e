# Sourcing Event Service — Operations

> **Service:** Sourcing Event Service (Service B)  
> **Technology Stack:** Python / FastAPI  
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
| **Application Runtime** | Python 3.11+ | Containerized via Docker |
| **Container Orchestration** | Kubernetes (or Docker Compose for local/dev) | Health probes map to `/health/live` and `/health/ready` |
| **Database** | SQL Server Express | Separate `sourcing_db` schema; single instance acceptable for non-prod |
| **Secrets Management** | Environment variables / Vault (prod) | API keys, DB credentials, JWT secrets never hardcoded |
| **TLS Termination** | API Gateway / Ingress controller | Services communicate over internal network (HTTP acceptable intra-cluster) |

### Containerization

**Dockerfile Example:**

```dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Image Tagging Strategy:**

- `latest` — Latest stable build from `main` branch
- `v1.2.3` — Semantic versioned releases
- `dev` — Development builds from `develop` branch

### Deployment Environments

| Environment | Purpose | Notes |
|---|---|---|
| `local` | Developer workstation | Docker Compose; mock Supplier Master Service available |
| `dev` | Integration testing | Both services deployed; shared dev DB schemas |
| `staging` | Pre-production validation | Production-like data (anonymized); full observability stack |
| `production` | Live traffic | HA configuration; read replicas for reporting queries |

---

## Environment Configuration

### Required Environment Variables

| Variable | Description | Example Value |
|---|---|---|
| `DATABASE_URL` | Connection string to `sourcing_db` | `mssql+pyodbc://user:pass@host:1433/sourcing_db?driver=ODBC+Driver+18+for+SQL+Server` |
| `JWT_PUBLIC_KEY` | Public key for JWT signature validation | `-----BEGIN PUBLIC KEY-----\n...` |
| `JWT_ISSUER` | Expected JWT issuer claim | `https://auth.procurement.internal` |
| `SUPPLIER_SERVICE_URL` | Base URL for Supplier Master Service | `https://supplier-service.internal/api/v1` |
| `SUPPLIER_SERVICE_API_KEY` | Internal API key for service-to-service auth | `abc123xyz...` (64 characters) |
| `ELIGIBILITY_CHECK_TIMEOUT` | Timeout for eligibility API calls (seconds) | `3.0` |
| `LOG_LEVEL` | Logging verbosity | `INFO`, `DEBUG`, `WARNING` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated list of allowed CORS origins | `https://buyer.procurement.internal,https://suppliers.procurement.com` |
| `RATE_LIMIT_ENABLED` | Enable rate limiting | `true`, `false` |
| `RATE_LIMIT_STORAGE` | Rate limit storage backend | `memory`, `redis` |
| `REDIS_URL` | Redis connection URL (if using Redis for rate limiting) | `redis://localhost:6379/0` |

### Optional Environment Variables

| Variable | Description | Default |
|---|---|---|
| `PORT` | HTTP port to bind | `8000` |
| `WORKERS` | Number of Uvicorn workers | `4` |
| `MAX_CONNECTIONS` | Database connection pool size | `10` |
| `REQUEST_TIMEOUT` | HTTP request timeout (seconds) | `30` |
| `ENABLE_METRICS` | Enable Prometheus metrics endpoint | `true` |

### Configuration Validation

On startup, the service validates that all required environment variables are present:

```python
# Pseudo-code for config validation
required_vars = [
    "DATABASE_URL",
    "JWT_PUBLIC_KEY",
    "JWT_ISSUER",
    "SUPPLIER_SERVICE_URL",
    "SUPPLIER_SERVICE_API_KEY"
]

for var in required_vars:
    if not os.getenv(var):
        raise RuntimeError(f"Missing required environment variable: {var}")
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
    port: 8000
  initialDelaySeconds: 10
  periodSeconds: 10
  timeoutSeconds: 2
  failureThreshold: 3
```

---

### Readiness Probe

**Endpoint:** `GET /health/ready`  
**Purpose:** Verify the service can accept traffic (database connected, dependencies reachable)

**Success Response:** `200 OK`

```json
{
  "status": "ready",
  "checks": {
    "database": "ok",
    "supplier_master_service": "ok"
  },
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Failure Response:** `503 Service Unavailable`

```json
{
  "status": "not_ready",
  "checks": {
    "database": "ok",
    "supplier_master_service": "error"
  },
  "errors": {
    "supplier_master_service": "Connection timeout after 3s"
  },
  "timestamp": "2026-05-13T10:00:00Z"
}
```

**Readiness Check Details:**

1. **Database Connection:** Executes `SELECT 1` query against `sourcing_db`
2. **Supplier Master Service:** Pings `GET /health/live` endpoint (with 3-second timeout)

**Kubernetes Configuration:**

```yaml
readinessProbe:
  httpGet:
    path: /health/ready
    port: 8000
  initialDelaySeconds: 15
  periodSeconds: 5
  timeoutSeconds: 3
  failureThreshold: 3
```

> **Note:** If the Supplier Master Service is unreachable, the readiness probe fails, preventing traffic from being routed to this pod until the dependency recovers.

---

## Observability

### Structured Logging

All logs are emitted as **JSON** to `stdout` for aggregation by log collectors (Fluentd, Logstash, etc.)

**Log Schema:**

```json
{
  "timestamp": "2026-05-13T10:00:00Z",
  "level": "info",
  "service": "sourcing-event-service",
  "correlation_id": "abc123xyz",
  "user_id": "b4c7d3e8-1234-5678-90ab-cdef12345678",
  "action": "BID_SUBMITTED",
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "bid_id": "4e8a7b2c-5678-9012-abcd-ef3456789012",
  "duration_ms": 342,
  "status_code": 201
}
```

**Key Fields:**

| Field | Description |
|---|---|
| `timestamp` | ISO 8601 UTC timestamp |
| `level` | Log level (`debug`, `info`, `warning`, `error`, `critical`) |
| `service` | Always `sourcing-event-service` |
| `correlation_id` | Distributed trace ID (propagated via `X-Correlation-ID` header) |
| `user_id` | User UUID from JWT `sub` claim |
| `action` | High-level action (e.g., `BID_SUBMITTED`, `EVENT_AWARDED`) |
| `duration_ms` | Request duration in milliseconds |
| `status_code` | HTTP response status code |

### Metrics (Prometheus)

**Metrics Endpoint:** `GET /metrics`

**Key Metrics:**

| Metric Name | Type | Description |
|---|---|---|
| `http_requests_total` | Counter | Total HTTP requests, labeled by `method`, `path`, `status_code` |
| `http_request_duration_seconds` | Histogram | Request latency distribution (p50, p95, p99) |
| `eligibility_check_duration_seconds` | Histogram | Latency of eligibility checks to Supplier Master Service |
| `eligibility_check_failures_total` | Counter | Total eligibility check failures, labeled by `reason` |
| `active_bids_total` | Gauge | Current count of non-withdrawn bids |
| `events_by_status` | Gauge | Count of events grouped by status |

**Example Prometheus Queries:**

```promql
# 95th percentile request latency
histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m]))

# Eligibility check failure rate
rate(eligibility_check_failures_total[5m]) / rate(eligibility_check_duration_seconds_count[5m])
```

### Distributed Tracing (OpenTelemetry)

**Trace Propagation:**

- Every incoming HTTP request extracts or generates a `correlation_id` from the `X-Correlation-ID` header
- This `correlation_id` is propagated to:
  - All database queries
  - All HTTP calls to the Supplier Master Service
  - All log entries
  - All audit log records

**Trace Context Format:** W3C Trace Context (`traceparent` header)

**Example Trace Span:**

```json
{
  "trace_id": "abc123xyz",
  "span_id": "span001",
  "parent_span_id": null,
  "operation": "POST /events/{event_id}/bids",
  "duration_ms": 342,
  "tags": {
    "http.method": "POST",
    "http.status_code": 201,
    "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
    "supplier_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6"
  },
  "child_spans": [
    {
      "span_id": "span002",
      "operation": "GET /suppliers/{id}/eligibility",
      "duration_ms": 87,
      "tags": {
        "http.method": "GET",
        "http.status_code": 200,
        "upstream_service": "supplier-master-service"
      }
    },
    {
      "span_id": "span003",
      "operation": "INSERT INTO bids",
      "duration_ms": 45,
      "tags": {
        "db.statement": "INSERT INTO bids ..."
      }
    }
  ]
}
```

> **Benefit:** A single bid submission can be traced end-to-end across both services by searching for the `correlation_id`.

### Alerting Rules

**Recommended Alerts:**

| Alert | Condition | Severity |
|---|---|---|
| High Error Rate | `rate(http_requests_total{status_code=~"5.."}[5m]) > 0.05` | Critical |
| Slow Response Time | `histogram_quantile(0.95, rate(http_request_duration_seconds_bucket[5m])) > 1.0` | Warning |
| Eligibility Check Failures | `rate(eligibility_check_failures_total[5m]) > 0.1` | Warning |
| Database Connection Pool Exhausted | `db_connection_pool_active >= db_connection_pool_max` | Critical |
| Service Unavailable | `up{job="sourcing-event-service"} == 0` | Critical |

---

## Database Management

### Migration Strategy

- **Tool:** Alembic (for Python) or Flyway
- **Versioning:** All schema changes tracked in numbered migration files (e.g., `001_initial_schema.sql`, `002_add_audit_log.sql`)
- **Deployment:** Migrations applied automatically on container startup (in `dev`) or manually pre-deployment (in `staging`/`production`)

**Example Alembic Command:**

```bash
# Generate migration
alembic revision --autogenerate -m "Add eligibility snapshot column"

# Apply migrations
alembic upgrade head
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

Current schema version tracked in `alembic_version` table:

```sql
SELECT version_num FROM alembic_version;
```

---

## Scaling Strategy

### Horizontal Scaling

The Sourcing Event Service is **stateless** and can be horizontally scaled:

- **Pod Autoscaling:** HorizontalPodAutoscaler (HPA) based on CPU (target: 70%) and memory (target: 80%)
- **Load Balancing:** Kubernetes Service distributes traffic across replicas
- **Session Affinity:** Not required (stateless)

**Kubernetes HPA Configuration:**

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: sourcing-event-service
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: sourcing-event-service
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
|---|---|
| **Read Scaling** | Read replicas for reporting queries (not implemented in v1) |
| **Write Scaling** | Vertical scaling (increase CPU/RAM); eventual migration to SQL Server Standard |
| **Connection Pooling** | PgBouncer / SQL Server connection pooling; pool size tuned per replica count |

**Connection Pool Sizing:**

```
Max Connections = (Number of Service Replicas) × (Connections per Replica)
Recommended: 10 connections per replica
```

### Performance Targets

| Metric | Target | Notes |
|---|---|---|
| **Bid Submission Latency** | < 500ms p95 | Including eligibility check |
| **Eligibility Check Latency** | < 300ms p95 | Upstream call to Supplier Master Service |
| **Event Creation Latency** | < 200ms p95 | Local database write |
| **API Throughput** | 1000 requests/sec | Per replica under load |

---

## Disaster Recovery

### Failure Scenarios & Recovery

| Scenario | Impact | Recovery Strategy | RTO | RPO |
|---|---|---|---|---|
| **Service Crash** | Requests fail for crashed pod | Kubernetes restarts pod; traffic rerouted | < 1 min | 0 |
| **Database Failure** | All writes fail | Restore from latest backup; replay transaction log | 4 hours | 15 min |
| **Supplier Master Service Unavailable** | Eligibility checks fail | Graceful degradation: return `503`, queue retries | N/A | N/A |
| **Complete Datacenter Outage** | All traffic fails | Failover to secondary region (if multi-region deployed) | 1 hour | 15 min |

### Graceful Degradation

**Eligibility Check Unavailability:**

- If the Supplier Master Service is unreachable, the Sourcing Event Service **does not create invitations or accept bids**
- Response: `503 Service Unavailable` with `ELIGIBILITY_CHECK_UNAVAILABLE` error code
- Rationale: Prevents inconsistent state where ineligible suppliers are invited or bid

**Database Degradation:**

- If the database connection pool is exhausted, new requests return `503 Service Unavailable`
- Health checks fail → traffic rerouted to healthy replicas

### Rollback Strategy

**Deployment Rollback:**

- Use Kubernetes rolling update strategy (`maxUnavailable: 1`, `maxSurge: 1`)
- If new deployment fails health checks, Kubernetes automatically stops rollout
- Manual rollback: `kubectl rollout undo deployment/sourcing-event-service`

**Database Migration Rollback:**

- Each migration includes a `downgrade()` function for reversibility
- Rollback command: `alembic downgrade -1` (downgrades one version)

---

*End of Operations Document*
