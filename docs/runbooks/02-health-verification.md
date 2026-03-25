# Runbook 02: Confirm All Services Healthy Before Accepting Live Bars

## Purpose

Verify that every ORB-CRT service is alive and connected to the database before allowing live market data to flow. Run this after startup (runbook 01) and after any service restart. A `health` failure means the container process is not responding; a `ready` failure means the service is running but cannot reach the database.

## Prerequisites

- [ ] Stack is running — runbook 01 completed, `docker compose ps` shows all services `Up`
- [ ] Ports 8001–8004 are accessible from the machine running these commands (localhost for a local stack)
- [ ] `curl` is available in the shell

## Exact Commands

```bash
# Health checks — confirms each service process is alive
curl -sf http://localhost:8001/health && echo "ingestor: OK" || echo "ingestor: FAIL"
curl -sf http://localhost:8002/health && echo "engine: OK" || echo "engine: FAIL"
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8004/health && echo "worker: OK" || echo "worker: FAIL"

# Ready checks — confirms service + database connectivity
curl -sf http://localhost:8001/ready && echo "ingestor ready: OK" || echo "ingestor ready: FAIL"
curl -sf http://localhost:8002/ready && echo "engine ready: OK" || echo "engine ready: FAIL"
curl -sf http://localhost:8003/ready && echo "alerter ready: OK" || echo "alerter ready: FAIL"
curl -sf http://localhost:8004/ready && echo "worker ready: OK" || echo "worker ready: FAIL"
```

## Expected Good Output

All 8 checks should print `OK`:

```
ingestor: OK
engine: OK
alerter: OK
worker: OK
ingestor ready: OK
engine ready: OK
alerter ready: OK
worker ready: OK
```

A 200 HTTP response from `/health` confirms the process is alive. A 200 from `/ready` confirms DB connectivity. Any `FAIL` means a check returned a non-2xx status or connection refused.

## Failure Signs

- **`FAIL` on `/health`:** The service container is not responding. Container may be crashed, restarting, or not yet started.
- **`OK` on `/health` but `FAIL` on `/ready`:** Service is alive but cannot reach the database. Usually indicates a DB startup race or misconfigured `DATABASE_URL`.
- **`curl: (7) Failed to connect`:** Port is not open — container is not running or port mapping is wrong.
- **All checks fail simultaneously:** The Docker network may be down or all services may have exited.

## Troubleshooting Steps

1. **Check which containers are actually running:**
   ```bash
   docker compose ps
   ```
   Any container showing `Restarting` or `Exited` needs investigation before the stack can accept bars.

2. **Check logs for a failing service:**
   ```bash
   docker compose logs ingestor --tail 30
   docker compose logs engine --tail 30
   docker compose logs alerter --tail 30
   docker compose logs worker --tail 30
   ```

3. **Verify postgres is healthy and accepting connections:**
   ```bash
   docker compose exec -T postgres pg_isready -U orbcrt -d orbcrt_db
   # Expected: /var/run/postgresql:5432 - accepting connections
   ```

4. **Check port mappings are as expected:**
   ```bash
   docker compose ps
   # Ports column should show: 0.0.0.0:8001->8000/tcp, 0.0.0.0:8002->8000/tcp, etc.
   ```

5. **Restart a single failing service:**
   ```bash
   docker compose restart <service_name>
   # Then re-run the health/ready check for that service
   curl -sf http://localhost:800X/health && echo "OK" || echo "FAIL"
   ```

6. **If postgres ready check fails for a service, check DATABASE_URL:**
   ```bash
   grep DATABASE_URL .env
   # Should be: postgresql+asyncpg://orbcrt:changeme@postgres:5432/orbcrt_db
   # The host must be "postgres" (the Docker compose service name), not "localhost"
   ```

## Rollback / Safe-Stop Steps

```bash
# If services are unhealthy and you need to stop accepting bars immediately:
docker compose stop alerter worker

# This stops delivery (alerter, worker) while preserving ingestor+engine.
# No alert_events or alert_delivery_attempts rows are lost — all state is in PostgreSQL.

# To fully stop the stack while you investigate:
docker compose stop

# See runbook 07 for the full safe-disable-delivery procedure.
```
