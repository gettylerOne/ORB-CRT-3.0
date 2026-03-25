# Runbook 01: Bring the Live Stack Up Cleanly

## Purpose

Bring all ORB-CRT services from a cold state to fully operational. This procedure covers first-run setup and subsequent starts after a previous `docker compose down`. Use this runbook before accepting any live bars from TradingView or running any verification procedures.

## Prerequisites

- [ ] Docker Desktop is running (or Docker Engine on Linux)
- [ ] `.env` file exists in the project root (copy from `.env.example` if not present: `cp .env.example .env`)
- [ ] `.env` has been configured for the target profile (`ENV_PROFILE=dev|shadow|live`)
- [ ] For `ENV_PROFILE=live`: `TELEGRAM_MODE=live`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID` must be set — services will refuse to start otherwise
- [ ] No conflicting processes on ports 8001, 8002, 8003, 8004 (ingestor, engine, alerter, worker)
- [ ] PostgreSQL is not already running on port 5432 outside Docker (would conflict with the compose postgres container)

## Exact Commands

```bash
# Step 1: Verify .env exists and env profile is set correctly
grep ENV_PROFILE .env

# Step 2: (First run or after code changes) Build all service images
docker compose build

# Step 3: Start all services in detached mode
docker compose up -d

# Step 4: Wait for migrations to complete before proceeding
# Ctrl-C is safe here — it only stops following the log; services keep running
docker compose logs -f migrations

# Step 5: Verify all containers are running
docker compose ps
```

## Expected Good Output

**Step 1 output:**
```
ENV_PROFILE=dev
```
(or `shadow` or `live` — must match intended operation)

**Step 4 — migrations complete successfully:**
```
migrations-1  | INFO  [alembic.runtime.migration] Running upgrade ...
migrations-1  | INFO  [alembic.runtime.migration] Running upgrade ... -> ... ok
migrations-1 exited with code 0
```

**Step 5 — all containers running:**
```
NAME           IMAGE        COMMAND       SERVICE      CREATED     STATUS
...-postgres   postgres:16  ...           postgres     ...         healthy
...-ingestor   ...          ...           ingestor     ...         Up
...-engine     ...          ...           engine       ...         Up
...-alerter    ...          ...           alerter      ...         Up
...-worker     ...          ...           worker       ...         Up
```

All 5 service containers should show `Up` or `healthy`. The `migrations` container will show `Exited (0)` — this is correct; it is a one-shot job.

## Failure Signs

- `migrations` container keeps restarting (exit code != 0): database connection failure or migration error
- `postgres` container not reaching `healthy` state: check `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` in `.env`
- Port binding error on start (`port is already allocated`): another process is using 8001-8004
- Any service container shows `Restarting` in `docker compose ps`: service failed to start — check logs
- `ENV_PROFILE=live` but services refuse to start: `TELEGRAM_MODE` mismatch or missing `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID`

## Troubleshooting Steps

1. **Check logs for the failing service:**
   ```bash
   docker compose logs migrations
   docker compose logs postgres
   docker compose logs ingestor
   docker compose logs engine
   docker compose logs alerter
   docker compose logs worker
   ```

2. **Verify database credentials in `.env` match what postgres container expects:**
   ```bash
   grep POSTGRES_USER .env
   grep POSTGRES_DB .env
   grep DATABASE_URL .env
   # DATABASE_URL should be: postgresql+asyncpg://orbcrt:changeme@postgres:5432/orbcrt_db
   ```

3. **Check if postgres is ready before migrations run:**
   ```bash
   docker compose exec -T postgres pg_isready -U orbcrt -d orbcrt_db
   # Expected: /var/run/postgresql:5432 - accepting connections
   ```

4. **Find port conflicts:**
   ```bash
   # On Linux/macOS:
   lsof -i :8001 -i :8002 -i :8003 -i :8004
   # On Windows:
   netstat -ano | findstr "8001\|8002\|8003\|8004"
   ```

5. **If `.env` is misconfigured, stop, fix, and restart:**
   ```bash
   docker compose down
   # edit .env
   docker compose up -d
   ```

## Rollback / Safe-Stop Steps

```bash
# Stop all services, preserve database volume (data survives):
docker compose down

# Stop all services AND destroy database volume (all data lost — use with care):
docker compose down -v

# Stop a single service only:
docker compose stop <service_name>
# e.g.: docker compose stop alerter
```

**Note:** `docker compose down` without `-v` preserves the `postgres_data` volume. All `alert_events`, `alert_delivery_attempts`, and session data survive the stop/start cycle. Use `docker compose down -v` only when you intentionally want a clean database (e.g., resetting a dev environment).
