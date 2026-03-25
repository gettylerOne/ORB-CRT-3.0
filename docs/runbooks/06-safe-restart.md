# Runbook 06: Restart One or More Services Without Losing Delivery State

## Purpose

Restart one or more services after a configuration change, code update, or transient failure — without losing in-flight delivery state or corrupting the database. Use this when a service needs to pick up a new `.env` setting, when you have deployed updated service images, or when a container has become unresponsive but the database is healthy.

## Prerequisites

- [ ] Stack is running (or was running and partially failed)
- [ ] You know which services need to be restarted (see options below)
- [ ] `.env` has been updated if the restart is triggered by a config change
- [ ] If restarting for a code change: new images must be built first (Option C)

## Exact Commands

```bash
# ─────────────────────────────────────────────────────────────
# Option A: Restart a single service (e.g., alerter after a config change)
# ─────────────────────────────────────────────────────────────
docker compose restart alerter

# Verify it came back healthy:
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8003/ready && echo "alerter ready: OK" || echo "alerter ready: FAIL"

# ─────────────────────────────────────────────────────────────
# Option B: Restart delivery services only (alerter + worker)
# Use when delivery config changed but ingestor/engine are fine
# ─────────────────────────────────────────────────────────────
docker compose restart alerter worker

# Verify both came back:
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8004/health && echo "worker: OK" || echo "worker: FAIL"
curl -sf http://localhost:8003/ready && echo "alerter ready: OK" || echo "alerter ready: FAIL"
curl -sf http://localhost:8004/ready && echo "worker ready: OK" || echo "worker ready: FAIL"

# ─────────────────────────────────────────────────────────────
# Option C: Full rebuild and restart (after code changes)
# Rebuilds all images, then brings the stack up
# ─────────────────────────────────────────────────────────────
docker compose build
docker compose up -d

# Verify all four services:
curl -sf http://localhost:8001/health && echo "ingestor: OK" || echo "ingestor: FAIL"
curl -sf http://localhost:8002/health && echo "engine: OK" || echo "engine: FAIL"
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8004/health && echo "worker: OK" || echo "worker: FAIL"
```

## Expected Good Output

All health and ready checks for restarted services return `OK`. For Option C, all 4 services return `OK`.

**For Option B (alerter + worker):**
```
alerter: OK
worker: OK
alerter ready: OK
worker ready: OK
```

## Failure Signs

- Service returns `FAIL` on health check immediately after restart: it may still be initializing — wait 5 seconds and retry
- Service returns `OK` on health but `FAIL` on ready: DB connection issue — check `docker compose logs <service> --tail 20`
- Container keeps restarting (`docker compose ps` shows `Restarting`): check logs for startup error — likely a missing or invalid `.env` value
- After `docker compose build`, images fail to build: check Dockerfile and requirements files for errors

## Troubleshooting Steps

1. **Check logs immediately after a failed restart:**
   ```bash
   docker compose logs alerter --tail 50
   docker compose logs worker --tail 50
   ```

2. **Verify the `.env` change was saved and is correct:**
   ```bash
   grep TELEGRAM_MODE .env
   grep ENV_PROFILE .env
   grep WORKER_BASE_BACKOFF_SECONDS .env
   ```

3. **If a service is stuck in Restarting, stop it and check the logs:**
   ```bash
   docker compose stop alerter
   docker compose logs alerter --tail 100
   # Fix the issue in .env or code, then restart
   docker compose start alerter
   ```

4. **Verify the new config was picked up (check startup log lines):**
   ```bash
   docker compose logs alerter --tail 20 | grep -i "profile\|telegram\|mode"
   docker compose logs worker --tail 20 | grep -i "profile\|retry\|backoff"
   ```

## Rollback / Safe-Stop Steps

**Delivery state is persisted in PostgreSQL.** Restarting services does NOT lose `alert_events` or `alert_delivery_attempts` rows. The worker will resume picking up retry candidates from the database on its next poll cycle after restart.

```bash
# If the restart fails and you want a clean full restart (DB data is preserved):
docker compose down
docker compose up -d

# If you need to roll back a code change, rebuild with the previous code:
git stash         # or git checkout <previous-sha>
docker compose build
docker compose up -d

# If you just want to stop all services without destroying data:
docker compose stop
```
