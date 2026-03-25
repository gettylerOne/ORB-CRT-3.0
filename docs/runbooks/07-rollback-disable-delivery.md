# Runbook 07: Stop Delivery Safely If Something Is Wrong

## Purpose

Disable alert delivery without losing data or corrupting database state. Use this when: delivery is misbehaving (wrong messages, unexpected retries, runaway sends), you need to pause delivery during a maintenance window, or you want to switch to stub mode while diagnosing a production Telegram issue. All options below preserve `alert_events` and `alert_delivery_attempts` rows.

## Prerequisites

- [ ] Stack is running (or partially running)
- [ ] You have identified whether you want to stop delivery only or stop all services
- [ ] For stub-mode switch: you have write access to `.env`

## Exact Commands

```bash
# ─────────────────────────────────────────────────────────────
# Option A: Stop delivery services only
# Ingestor + engine continue accepting and processing bars,
# but NO alerts will be sent to Telegram.
# ─────────────────────────────────────────────────────────────
docker compose stop alerter worker

# Confirm they have stopped:
docker compose ps
# alerter and worker should show "Exited" or not appear

# ─────────────────────────────────────────────────────────────
# Option B: Stop all services completely
# No bars accepted, no engine processing, no delivery.
# Use when the entire stack must be halted.
# ─────────────────────────────────────────────────────────────
docker compose stop

# Confirm all containers are stopped:
docker compose ps
# All services should show "Exited"

# ─────────────────────────────────────────────────────────────
# Option C: Switch to stub mode (services run, Telegram NOT called)
# Use when you want delivery to continue functioning (retry processing,
# DB writes) but without making real Telegram API calls.
# 1. Edit .env:
#      TELEGRAM_MODE=stub
# 2. Restart delivery services to pick up the change:
docker compose restart alerter worker

# 3. Verify stub mode is active in service logs:
docker compose logs alerter --tail 5 | grep -i telegram
docker compose logs worker --tail 5 | grep -i telegram
# Expected: log lines showing stub/mode=stub initialization
```

## Expected Good Output

**Option A** — `docker compose ps` shows:
```
postgres     Up (healthy)
migrations   Exited (0)
ingestor     Up
engine       Up
alerter      Exited (0) or not listed
worker       Exited (0) or not listed
```

**Option C** — logs confirm stub mode:
```
alerter-1  | INFO  telegram_mode=stub — delivery calls will be stubbed
```

## Failure Signs

- `docker compose stop` hangs for more than 30 seconds: container may be stuck in a signal handler — force stop with `docker compose kill <service>` (data-safe; uses SIGKILL)
- After Option C restart, logs still show `telegram_mode=live`: the `.env` change was not saved or the service is using a cached image — rebuild: `docker compose build alerter worker && docker compose up -d alerter worker`
- After Option A, alerter or worker containers show `Restarting` instead of `Exited`: use `docker compose kill alerter worker` to force stop

## Troubleshooting Steps

1. **Force-stop a container that will not stop cleanly:**
   ```bash
   docker compose kill alerter
   docker compose kill worker
   # Verify:
   docker compose ps
   ```

2. **Verify stub mode took effect (Option C):**
   ```bash
   grep TELEGRAM_MODE .env
   # Expected: TELEGRAM_MODE=stub
   docker compose logs alerter --tail 20
   docker compose logs worker --tail 20
   ```

3. **Check delivery state in DB after a stop to confirm no data was lost:**
   ```bash
   docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
     "SELECT count(*) FROM alert_events;"
   docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
     "SELECT delivery_status, count(*) FROM alert_delivery_attempts GROUP BY delivery_status;"
   ```

4. **If postgres also needs to stop (full maintenance):**
   ```bash
   docker compose stop postgres
   # Note: this means migrations and all services cannot start until postgres is restarted
   ```

## Rollback / Safe-Stop Steps

Delivery state is preserved in the database. When you are ready to resume:

```bash
# Resume delivery services (Option A recovery):
docker compose start alerter worker

# Verify they are healthy before trusting delivery:
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8004/health && echo "worker: OK" || echo "worker: FAIL"

# Resume full stack (Option B recovery):
docker compose up -d

# Switch back to live mode (Option C recovery):
# 1. Edit .env:
#      TELEGRAM_MODE=live
# 2. Restart:
docker compose restart alerter worker

# IMPORTANT: Worker retry candidates that expired during downtime will be marked
# failed_terminal on the next poll cycle. Check for stranded retry_pending rows:
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT id, alert_event_id, attempt_number, delivery_status, attempted_at FROM alert_delivery_attempts WHERE delivery_status = 'retry_pending' ORDER BY attempted_at;"
# Any rows beyond WORKER_RETRY_WINDOW_SECONDS age will be marked failed_terminal on next worker poll.
```
