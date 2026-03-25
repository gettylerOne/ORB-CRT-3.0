# Runbook 04: Read DB State and Interpret Retry/Dedupe Outcomes

## Purpose

Guide the operator through reading delivery attempt rows, interpreting retry states, and confirming dedupe correctness after an alert fires. Use this when a delivery outcome is ambiguous, when you suspect a duplicate alert was sent, when a retry is not firing as expected, or when `scripts/verify_delivery.py` returns `AMBIGUOUS` or `FAIL`. This runbook explains what each delivery state means and how to interpret the retry progression.

## Prerequisites

- [ ] Stack is running (postgres container must be up for psql access)
- [ ] You have an alert event ID or instrument name to investigate
- [ ] Basic familiarity with `docker compose exec` commands

## Exact Commands

```bash
# ─────────────────────────────────────────────────────────────
# 1. List all delivery attempts for a given alert event
#    Shows the full retry progression: attempt 1, attempt 2, etc.
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT d.attempt_number, d.delivery_status, d.attempted_at, d.provider_response->>'sent_text' AS sent_text FROM alert_delivery_attempts d WHERE d.alert_event_id = <ID> ORDER BY d.id;"

# ─────────────────────────────────────────────────────────────
# 2. Find all retry_pending attempts (possibly stuck deliveries)
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT d.id, d.alert_event_id, d.attempt_number, d.delivery_status, d.attempted_at FROM alert_delivery_attempts d WHERE d.delivery_status = 'retry_pending' ORDER BY d.attempted_at;"

# ─────────────────────────────────────────────────────────────
# 3. Check duplicate protection — dedupe_key should be unique per alert
#    This query returns rows only if a violation exists (bad: any rows returned)
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT dedupe_key, count(*) FROM alert_events GROUP BY dedupe_key HAVING count(*) > 1;"

# ─────────────────────────────────────────────────────────────
# 4. Check for duplicate delivered rows per alert (should be exactly 1)
#    This query returns rows only if a delivery duplicate exists (bad: any rows)
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT d.alert_event_id, count(*) FROM alert_delivery_attempts d WHERE d.delivery_status = 'delivered' GROUP BY d.alert_event_id HAVING count(*) > 1;"

# ─────────────────────────────────────────────────────────────
# 5. Find delivery state for all recent alerts (last 10)
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT e.id, e.instrument, e.strategy, e.direction, d.attempt_number, d.delivery_status, d.attempted_at FROM alert_events e LEFT JOIN alert_delivery_attempts d ON d.alert_event_id = e.id ORDER BY e.id DESC LIMIT 10;"

# ─────────────────────────────────────────────────────────────
# 6. Check specific dedupe key — must return count=1
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT count(*) FROM alert_events WHERE dedupe_key = '<dedupe_key_value>';"
```

## Expected Good Output

**Command 1 — happy path (single delivered attempt):**
```
1|delivered|2026-03-25T14:29:55Z|SHORT MES1! Entry: 5950.25 Stop: 5960.00 Target: 5920.00
```

**Command 1 — retry path (forced failure then recovered):**
```
1|retry_pending|2026-03-25T14:29:55Z|
2|delivered|2026-03-25T14:30:40Z|SHORT MES1! Entry: 5950.25 Stop: 5960.00 Target: 5920.00
```

**Commands 3 and 4 — correct (no duplicates):** Zero rows returned (silence is correct).

**Command 6 — correct dedupe count:** `1`

## Delivery State Interpretation Guide

| State | Meaning | What to expect next |
|-------|---------|---------------------|
| `delivered` | Telegram accepted the message. The alert reached the channel. | No further action needed. This is the happy path. |
| `retry_pending` | Attempt failed with a transient error. Worker will retry within the retry window. | Worker picks this up on next poll (every `WORKER_POLL_SECONDS=30`). Only eligible if within `WORKER_RETRY_WINDOW_SECONDS=900` and backoff window satisfied. |
| `failed_terminal` | Either max retries exhausted (`WORKER_MAX_RETRIES=3`) or the retry window expired (`WORKER_RETRY_WINDOW_SECONDS=900`). Delivery permanently failed. | No further automatic retry. Operator action required to investigate cause. |

**Retry backoff formula:** `next_attempt_at = attempted_at + WORKER_BASE_BACKOFF_SECONDS * 2^(attempt_number - 1)`

With defaults (`WORKER_BASE_BACKOFF_SECONDS=30`):
- Attempt 1 fails → attempt 2 eligible after 30 seconds
- Attempt 2 fails → attempt 3 eligible after 60 seconds
- Attempt 3 fails → attempt 4 eligible after 120 seconds (if within window)

**Dedupe protection:**
- `uq_alert_events_dedupe_key` — uniqueness constraint on `dedupe_key` column prevents duplicate `alert_events` rows for the same alert
- A second identical TradingView webhook resend will be rejected with HTTP 409 at the ingestor level before it reaches the engine
- Correctly behaving system: exactly 1 `alert_events` row per unique alert, and exactly 1 `delivered` row per `alert_event_id`

## Failure Signs

- **Multiple `dedupe_key` values with count > 1:** Constraint violation — investigate immediately. This should be impossible due to DB uniqueness constraint.
- **Multiple `delivered` rows for same `alert_event_id`:** Indicates a bug in delivery logic. The worker should never produce two `delivered` rows.
- **`retry_pending` row with `attempted_at` older than 900 seconds and no follow-up row:** The retry window has expired. Worker will mark it `failed_terminal` on next poll but will not retry.
- **`retry_pending` row present but `POST /run-once` returns count=0:** The backoff window is not yet satisfied — time since `attempted_at` is less than `WORKER_BASE_BACKOFF_SECONDS * 2^(attempt-1)`. Wait or use the time-shift step from runbook 05.
- **No rows at all for an instrument:** The alert did not fire. Check engine logs: `docker compose logs engine --tail 100 | grep -i alert`

## Troubleshooting Steps

1. **Trigger worker retry manually if backoff window is satisfied:**
   ```bash
   curl -s -X POST http://localhost:8004/run-once
   # Expected: {"processed": [...], "count": N}  where N >= 1
   ```

2. **Check worker logs for retry processing:**
   ```bash
   docker compose logs worker --tail 30
   ```

3. **Inspect the backoff window for a specific retry_pending attempt:**
   ```bash
   docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
     "SELECT d.id, d.attempt_number, d.attempted_at, now() - d.attempted_at AS age FROM alert_delivery_attempts d WHERE d.delivery_status = 'retry_pending';"
   # Compare age to WORKER_BASE_BACKOFF_SECONDS * 2^(attempt_number - 1)
   ```

4. **Check if the retry window has expired:**
   ```bash
   grep WORKER_RETRY_WINDOW_SECONDS .env
   # Default: 900 seconds (15 minutes)
   # If attempted_at is more than 900 seconds ago, it will be marked failed_terminal, not retried
   ```

5. **Investigate a `failed_terminal` outcome:**
   ```bash
   docker compose logs alerter --tail 50 | grep -i "telegram\|error\|fail"
   docker compose logs worker --tail 50 | grep -i "telegram\|error\|fail"
   ```

## Rollback / Safe-Stop Steps

This is a read-only investigation procedure. No database rows are modified. No rollback is needed.

To attempt a manual retry after identifying a stuck `retry_pending` row, use runbook 05 (forced-failure check) for the time-shift technique, or simply wait for the worker poll loop to pick it up within the retry window.
