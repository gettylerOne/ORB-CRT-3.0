# Runbook 03: Confirm a Live Alert Delivered Correctly End-to-End

## Purpose

Verify that a specific alert was fired and delivered via Telegram with correct content. The primary path uses `scripts/verify_delivery.py` which queries the database and generates a structured evidence record. Use this after any live session to confirm delivery correctness, or to diagnose a delivery outcome. The fallback path (raw psql) is documented for operators who need direct DB access.

## Prerequisites

- [ ] Stack is running and healthy (runbook 02 complete)
- [ ] At least one alert has fired during the session (engine has processed bars that triggered an alert)
- [ ] `python` (3.12) is available in the shell
- [ ] You have either an `alert_event_id` (exact) or an `instrument` + `date` to search by

## Exact Commands

### Primary Path — Verification Script

```bash
# Verify by exact alert event ID (most precise)
python scripts/verify_delivery.py --alert-event-id 42

# Verify by instrument name (most recent alert for that instrument today)
python scripts/verify_delivery.py --instrument MES1!

# Verify by instrument and specific date (YYYY-MM-DD)
python scripts/verify_delivery.py --instrument MES1! --date 2026-03-25

# Write evidence file to a custom location (default: docs/runbooks/evidence/)
python scripts/verify_delivery.py --alert-event-id 42 --output-dir /tmp/evidence
```

### Fallback Path — Raw psql

```bash
# Find recent alert events for an instrument
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT id, instrument, strategy, alert_id, dedupe_key, direction, entry, stop, target, surfaced_at FROM alert_events WHERE instrument = 'MES1!' ORDER BY id DESC LIMIT 5;"

# Check all delivery attempts for a specific alert event
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT attempt_number, delivery_status, attempted_at, provider_response->>'sent_text' AS sent_text FROM alert_delivery_attempts WHERE alert_event_id = 42 ORDER BY id;"

# Check dedupe protection — must return exactly 1
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT count(*) FROM alert_events WHERE dedupe_key = '<dedupe_key_value>';"

# Count delivered attempts for an alert — should be exactly 1
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT count(*) FROM alert_delivery_attempts WHERE alert_event_id = 42 AND delivery_status = 'delivered';"
```

## Expected Good Output

**Verification script (primary path):**
```
Querying alert_events for instrument=MES1! date=2026-03-25...
Alert event found: id=42, strategy=CRT-P8b, direction=SHORT
Delivery attempts: 1 row(s) found
  attempt_number=1  delivery_status=delivered  attempted_at=2026-03-25T14:29:55Z
Dedupe check: 1 alert_events row for dedupe_key=<value> — OK
Duplicate delivery check: 1 delivered row for alert_event_id=42 — OK
Content check: sent_text contains instrument, direction, entry, stop, target — OK
Evidence file written: docs/runbooks/evidence/20260325-142955-verify-MES1.md

DELIVERY VERDICT: TRUSTED SUCCESS
```
Script exits with code 0.

**Fallback psql path:**
- `alert_events` query returns 1–5 rows with instrument, strategy, direction, entry, stop, target values populated
- `alert_delivery_attempts` query returns rows with `delivery_status=delivered` for the expected attempt
- Dedupe count returns `1`

## Failure Signs

- Script prints `DELIVERY VERDICT: AMBIGUOUS`: delivery state is unclear — a `retry_pending` row exists within the retry window. Re-run after the worker's next poll cycle.
- Script prints `DELIVERY VERDICT: FAIL`: no alert_events row found, delivery permanently failed (`failed_terminal`), or duplicate delivered rows detected.
- Script exits with code 1: check the error output for the specific check that failed.
- psql query returns 0 rows for `alert_events`: the alert did not fire — check engine logs.
- `delivery_status=retry_pending` with no subsequent `delivered` row and `attempted_at` is old: delivery is stuck — see runbook 04.

## Troubleshooting Steps

1. **Confirm the alert actually fired (check engine logs):**
   ```bash
   docker compose logs engine --tail 100 | grep -i "alert\|fired\|CRT\|ORB"
   ```

2. **Check if alerter received and processed the alert:**
   ```bash
   docker compose logs alerter --tail 50 | grep -i "alert\|deliver\|telegram"
   ```

3. **Inspect delivery state directly:**
   ```bash
   docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
     "SELECT e.id, e.instrument, e.strategy, d.attempt_number, d.delivery_status, d.attempted_at FROM alert_events e LEFT JOIN alert_delivery_attempts d ON d.alert_event_id = e.id ORDER BY e.id DESC LIMIT 10;"
   ```

4. **If `retry_pending` and need to force worker to retry now:**
   ```bash
   curl -s -X POST http://localhost:8004/run-once
   # Then re-run the verification script
   python scripts/verify_delivery.py --alert-event-id <id>
   ```

5. **Check the worker retry window — is the attempt too old?**
   ```bash
   grep WORKER_RETRY_WINDOW_SECONDS .env
   # Default: 900 (15 minutes). Attempts older than this cannot be retried.
   ```

## Rollback / Safe-Stop Steps

This is a read-only verification procedure. No changes are made to database state. No rollback is needed.

If the `scripts/verify_delivery.py` script is not yet available (e.g., first run before scripts are set up), use the fallback psql commands above to inspect delivery state manually.
