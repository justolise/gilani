# GilaniAI — Local Infrastructure

> Local Docker Compose setup for GilaniAI development.

## Services

| Service               | Image                          | Local port                                         | Purpose                                 |
| --------------------- | ------------------------------ | -------------------------------------------------- | --------------------------------------- |
| PostgreSQL + pgvector | `pgvector/pgvector:0.8.0-pg17` | `127.0.0.1:5433`                                   | Application database with vector search |
| Redis                 | `redis:7-alpine`               | `127.0.0.1:6380`                                   | Cache, rate limits, job queues          |
| MinIO                 | `minio/minio:latest`           | `127.0.0.1:9000` (API), `127.0.0.1:9001` (console) | Local S3-compatible object storage      |

All ports are bound to `127.0.0.1` only. Services are not exposed to the network.

## Setup

```sh
# 1. Copy the environment file
cp .env.local.example .env

# 2. Edit .env to set your local passwords (do not use production credentials)
#    POSTGRES_PASSWORD, REDIS_PASSWORD, MINIO_ROOT_USER, MINIO_ROOT_PASSWORD

# 3. Start all services
docker compose up -d

# 4. Verify health
docker compose ps
```

## Verification

```sh
# Check all services are healthy
docker compose ps

# PostgreSQL — confirm pgvector is installed
docker compose exec postgres psql -U gilani_app -d gilani -c "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"

# Redis — confirm connectivity
docker compose exec redis redis-cli -a "$REDIS_PASSWORD" ping

# MinIO — open the console
# Navigate to http://127.0.0.1:9001 in your browser
# Log in with MINIO_ROOT_USER / MINIO_ROOT_PASSWORD
```

## Connection configuration

Configure these in `apps/api/.env` (copy from `apps/api/.env.example`):

```env
DATABASE_URL=postgresql+asyncpg://gilani_app:YOUR_POSTGRES_PASSWORD@127.0.0.1:5433/gilani
DATABASE_MIGRATION_URL=postgresql://gilani_app:YOUR_POSTGRES_PASSWORD@127.0.0.1:5433/gilani
REDIS_URL=redis://:YOUR_REDIS_PASSWORD@127.0.0.1:6380/0
```

For MinIO (Phase 2+):

```env
MINIO_ENDPOINT=http://127.0.0.1:9000
MINIO_ACCESS_KEY=gilani_minio
MINIO_SECRET_KEY=YOUR_MINIO_PASSWORD
MINIO_BUCKET=gilani-dev
```

## Shutdown

```sh
# Stop services (data is preserved in named volumes)
docker compose down

# Stop and remove containers but keep volumes
docker compose down --remove-orphans

# DANGER: Remove containers AND all data volumes (irreversible locally)
# Only run this if you need a clean local reset.
# docker compose down -v
```

## Troubleshooting

**Port 5433 already in use:**
Check for a conflicting PostgreSQL container: `docker ps | grep 5433`. The existing `pgvector` container already uses this port for GilaniAI development.

**Port 6380 already in use:**
Check for a conflicting Redis container: `docker ps | grep 6380`. The existing `gilani-redis` container already uses this port.

**MinIO minio-init fails:**
Wait for MinIO to report healthy, then re-run: `docker compose up minio-init`.

**Services not starting:**
Check logs: `docker compose logs <service-name>`.

## Named volumes

| Volume                 | Purpose                   |
| ---------------------- | ------------------------- |
| `gilani_pgvector_data` | PostgreSQL data directory |
| `gilani_minio_data`    | MinIO object storage data |

Redis uses no persistent volume (ephemeral cache is acceptable locally).
