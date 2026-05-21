# Shared Infrastructure Stack

A Docker Compose stack providing common backing services for the procurement microservices (Supplier Master Service & Sourcing Event Service).

---

## What's Included

| # | Service | Image | Purpose |
|---|---|---|---|
| 1 | **PostgreSQL 16** | `postgres:16-alpine` | Shared relational database |
| 2 | **CloudBeaver** | `dbeaver/cloudbeaver:latest` | Web-based DB management UI (DBeaver) |
| 3 | **MongoDB 7** | `mongo:7` | Shared document database |
| 4 | **Mongo Express** | `mongo-express:latest` | Web-based MongoDB GUI |
| 5 | **Jaeger** | `jaegertracing/all-in-one:1.57` | Distributed tracing (OTLP-ready) |

---

## Quick Start

```bash
# 1. Start the stack
docker compose up -d

# 2. Check status
docker compose ps

# 3. View logs
docker compose logs -f

# 4. Stop the stack (keeps data)
docker compose down

# 5. Stop + wipe all data
docker compose down -v
```

---

## Access Points (from your host machine)

| Service | URL / Endpoint | Default Credentials |
|---|---|---|
| **PostgreSQL** | `localhost:5432` | `admin` / `admin123` |
| **CloudBeaver UI** | http://localhost:8978 | Create admin on first launch |
| **MongoDB** | `localhost:27017` | `admin` / `admin123` |
| **Mongo Express UI** | http://localhost:8081 | `admin` / `admin123` |
| **Jaeger UI** | http://localhost:16686 | None |
| **Jaeger OTLP gRPC** | `localhost:4317` | — (used by services) |
| **Jaeger OTLP HTTP** | `localhost:4318` | — (used by services) |

> ⚠️ Default credentials are in `.env`. **Change them before any non-local use.**

---

## Connecting Your Microservices

### Option A — Microservice runs in a container on the same network

Add this to your microservice's `docker-compose.yml` (or run with `--network shared-infra-net`):

```yaml
services:
  supplier-master-service:
    # ...
    networks:
      - shared-infra-net

networks:
  shared-infra-net:
    external: true
```

Then connect using **container hostnames** (not localhost):

| Service | Connection String |
|---|---|
| PostgreSQL | `postgresql://admin:admin123@postgres:5432/procurement` |
| MongoDB | `mongodb://admin:admin123@mongodb:27017/?authSource=admin` |
| Jaeger OTLP gRPC | `jaeger:4317` |
| Jaeger OTLP HTTP | `http://jaeger:4318` |

### Option B — Microservice runs on host (outside Docker)

Use `localhost` with the published ports:

| Service | Connection String |
|---|---|
| PostgreSQL | `postgresql://admin:admin123@localhost:5432/procurement` |
| MongoDB | `mongodb://admin:admin123@localhost:27017/?authSource=admin` |
| Jaeger OTLP gRPC | `localhost:4317` |
| Jaeger OTLP HTTP | `http://localhost:4318` |

---

## First-Time Setup of CloudBeaver

1. Navigate to http://localhost:8978
2. CloudBeaver will prompt you to create the initial admin user.
3. Once logged in, add a new connection:
   - **Driver:** PostgreSQL
   - **Host:** `postgres` (container name) or `host.docker.internal`
   - **Port:** `5432`
   - **Database:** `procurement`
   - **User / Password:** `admin` / `admin123`

CloudBeaver can also connect to the MongoDB container using its Mongo driver.

---

## Suggested Schema Layout

For the procurement platform, create per-service schemas inside the `procurement` database:

```sql
CREATE SCHEMA supplier_db;
CREATE SCHEMA sourcing_db;
```

Each microservice should only have grants on its own schema, enforcing logical isolation.

---

## File Structure

```
.
├── docker-compose.yml   # The stack definition
├── .env                 # Credentials & port config (gitignore this!)
└── README.md            # This file
```

---

## Volumes

| Volume Name | Purpose |
|---|---|
| `shared_postgres_data` | PostgreSQL data files |
| `shared_cloudbeaver_data` | CloudBeaver workspace & saved connections |
| `shared_mongo_data` | MongoDB data files |
| `shared_mongo_config` | MongoDB config server data |

Data survives `docker compose down`. Use `docker compose down -v` to wipe.

---

## Troubleshooting

| Symptom | Likely Cause / Fix |
|---|---|
| Port already in use | Another process is bound to that port; change it in `.env` |
| `mongo-express` keeps restarting | MongoDB not yet healthy — wait 10–20s on first start |
| CloudBeaver shows "connection refused" to `postgres` | Make sure connection uses container name `postgres`, not `localhost` |
| Traces not appearing in Jaeger | Confirm your service exports to `4317` (gRPC) or `4318` (HTTP) using the OTLP exporter |
