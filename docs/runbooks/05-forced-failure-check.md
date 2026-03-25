# Runbook 05: Exercise the Retry Path Safely Without Real Telegram Failure

## Purpose

Prove that the worker retry path functions correctly by forcing attempt 1 to fail, verifying the `retry_pending` state is recorded, triggering the retry via `/run-once`, and confirming attempt 2 reaches `delivered`. All steps are performed in stub mode — this procedure does NOT make real Telegram API calls and does NOT require a live Telegram failure to exercise the retry path.

**CRITICAL SAFETY WARNING:** This runbook MUST be run with `TELEGRAM_MODE=stub`. Never run this procedure with `TELEGRAM_MODE=live` against a real Telegram channel. The forced-failure env var is a verification-only control that suppresses real delivery.

## Prerequisites

- [ ] Stack is running and healthy (runbook 02 complete)
- [ ] `TELEGRAM_MODE=stub` is set in `.env` — VERIFY THIS FIRST
- [ ] `ENV_PROFILE=dev` or `ENV_PROFILE=test` — NOT `live`
- [ ] `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` is currently empty (clean state before starting)
- [ ] `python` (3.12) is available for the verification step

## Exact Commands

```bash
# ─────────────────────────────────────────────────────────────
# Step 1: Verify stub mode is active (MUST be stub, not live)
# ─────────────────────────────────────────────────────────────
grep TELEGRAM_MODE .env
# Expected: TELEGRAM_MODE=stub

# Verify ENV_PROFILE is not live
grep ENV_PROFILE .env
# Expected: ENV_PROFILE=dev  (or test — NOT live)

# ─────────────────────────────────────────────────────────────
# Step 2: Set the forced-failure instrument substring in .env
# Edit .env and add or set this line:
#   TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=RETRY
# Then verify:
# ─────────────────────────────────────────────────────────────
grep TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING .env
# Expected: TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=RETRY

# ─────────────────────────────────────────────────────────────
# Step 3: Restart alerter and worker to pick up the env change
# ─────────────────────────────────────────────────────────────
docker compose restart alerter worker

# Verify both came back healthy:
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8004/health && echo "worker: OK" || echo "worker: FAIL"

# ─────────────────────────────────────────────────────────────
# Step 4: Ingest a bar sequence that triggers an alert for
#         a RETRY-containing instrument.
#         Recommended: use the existing smoke test.
# ─────────────────────────────────────────────────────────────
pytest tests/smoke/test_live_proof_duprejection_workerretry.py::test_liveproof_worker_retry_after_forced_failure -x -v
# Expected: PASSED (the test handles bar ingestion, time-shift, retry trigger, and assertion)

# Alternative: run the verification script after manual bar ingestion
# (See tests/smoke/test_live_proof_duprejection_workerretry.py for the exact bar sequence
# to send manually via POST http://localhost:8001/bars with instrument containing "RETRY")

# ─────────────────────────────────────────────────────────────
# Step 5: Verify attempt 1 is retry_pending
# (If running manually rather than via smoke test)
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT d.attempt_number, d.delivery_status FROM alert_delivery_attempts d JOIN alert_events e ON e.id = d.alert_event_id WHERE e.instrument LIKE '%RETRY%' ORDER BY d.id DESC LIMIT 5;"
# Expected: 1|retry_pending

# ─────────────────────────────────────────────────────────────
# Step 6: Time-shift the retry_pending attempt backward to
#         satisfy the worker's backoff window
# (The smoke test does this automatically; only needed for manual path)
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -c \
  "UPDATE alert_delivery_attempts SET attempted_at = attempted_at - interval '60 seconds' WHERE id IN (SELECT d.id FROM alert_delivery_attempts d JOIN alert_events e ON e.id = d.alert_event_id WHERE e.instrument LIKE '%RETRY%' AND d.delivery_status = 'retry_pending');"

# ─────────────────────────────────────────────────────────────
# Step 7: Trigger worker retry manually
# ─────────────────────────────────────────────────────────────
curl -s -X POST http://localhost:8004/run-once
# Expected: {"processed": [...], "count": 1}  (or more)
# If count=0: backoff window not satisfied — re-run Step 6 then retry Step 7

# ─────────────────────────────────────────────────────────────
# Step 8: Verify retry succeeded — attempt 2 is delivered
# ─────────────────────────────────────────────────────────────
docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
  "SELECT d.attempt_number, d.delivery_status FROM alert_delivery_attempts d JOIN alert_events e ON e.id = d.alert_event_id WHERE e.instrument LIKE '%RETRY%' ORDER BY d.id DESC LIMIT 5;"
# Expected:
#   1|retry_pending
#   2|delivered

# ─────────────────────────────────────────────────────────────
# Step 9: Run the verification script for evidence capture
# ─────────────────────────────────────────────────────────────
python scripts/verify_delivery.py --instrument MES-RETRY --date $(date +%Y-%m-%d)
# Expected: DELIVERY VERDICT: TRUSTED SUCCESS
# Evidence file written to docs/runbooks/evidence/

# ─────────────────────────────────────────────────────────────
# Step 10: CRITICAL — Reset the forced-failure env var
# Edit .env and set:
#   TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=
# (empty value — no substring, forced-failure disabled)
# Then restart services and verify the reset:
# ─────────────────────────────────────────────────────────────
docker compose restart alerter worker

grep TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING .env
# Expected: TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=  (empty — the = sign with nothing after it)

# Confirm alerter and worker are healthy after reset:
curl -sf http://localhost:8003/health && echo "alerter: OK" || echo "alerter: FAIL"
curl -sf http://localhost:8004/health && echo "worker: OK" || echo "worker: FAIL"
```

## Expected Good Output

**After Step 4 (smoke test path):** `PASSED` with test output showing bar ingestion, `retry_pending` assertion, time-shift, and `delivered` assertion all pass.

**After Step 8 (manual path):** Two rows returned — `1|retry_pending` and `2|delivered`.

**After Step 9 (verification script):**
```
DELIVERY VERDICT: TRUSTED SUCCESS
```
Evidence file written to `docs/runbooks/evidence/`.

**After Step 10 (reset):**
```
TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=
alerter: OK
worker: OK
```

## Failure Signs

- `grep TELEGRAM_MODE .env` returns `TELEGRAM_MODE=live`: STOP — do not proceed. Set `TELEGRAM_MODE=stub` and restart before continuing.
- Step 7 returns `{"processed": [], "count": 0}`: backoff window not satisfied. Re-run the time-shift SQL in Step 6 and retry Step 7.
- No `retry_pending` rows after Step 4: the instrument name may not contain the forced-failure substring. Check the exact instrument name and verify `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` matches.
- Smoke test fails with "TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING not set": Step 2 was not completed or services were not restarted in Step 3.
- `DELIVERY VERDICT: AMBIGUOUS` from verification script: attempt 2 may not have appeared yet — re-run Step 7 then Step 9.
- After Step 10, subsequent live session alerts have `retry_pending` for non-RETRY instruments: `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` was not properly cleared or services were not restarted. Repeat Step 10.

## Troubleshooting Steps

1. **If `/run-once` returns count=0, re-run the time-shift SQL:**
   ```bash
   docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -c \
     "UPDATE alert_delivery_attempts SET attempted_at = attempted_at - interval '60 seconds' WHERE id IN (SELECT d.id FROM alert_delivery_attempts d JOIN alert_events e ON e.id = d.alert_event_id WHERE e.instrument LIKE '%RETRY%' AND d.delivery_status = 'retry_pending');"
   curl -s -X POST http://localhost:8004/run-once
   ```

2. **Check worker logs for retry processing:**
   ```bash
   docker compose logs worker --tail 20
   ```

3. **Verify the instrument name contains the substring:**
   ```bash
   docker compose exec -T postgres psql -U orbcrt -d orbcrt_db -t -A -F '|' -c \
     "SELECT instrument FROM alert_events ORDER BY id DESC LIMIT 5;"
   grep TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING .env
   # The configured substring must be contained within the instrument name
   ```

4. **Verify forced-failure config took effect in alerter logs:**
   ```bash
   docker compose logs alerter --tail 30 | grep -i "retry\|force\|instrument"
   ```

## Rollback / Safe-Stop Steps

```bash
# ALWAYS perform Step 10 to clear the forced-failure env var before resuming any live session:
# 1. Edit .env:
#      TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=
# 2. Restart delivery services:
docker compose restart alerter worker

# 3. Verify the env var is cleared:
grep TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING .env
# Expected: TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=

# The test alert data left in the database (alert_events + alert_delivery_attempts rows)
# from this procedure is harmless — it does not affect future live alerts.
# If you want a clean DB, use: docker compose down -v && docker compose up -d
# (this destroys ALL data including any production records)
```
