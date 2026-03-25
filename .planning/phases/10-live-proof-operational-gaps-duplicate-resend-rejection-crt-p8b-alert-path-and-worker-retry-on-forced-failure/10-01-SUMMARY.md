---
phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
plan: "01"
subsystem: testing
tags: [smoke-test, duplicate-rejection, worker-retry, pytest, postgresql, docker, live-stack]

requires:
  - phase: 09-tradingview-webhook-adapter-and-live-ingest-wiring
    provides: `POST /bars/tradingview` duplicate handling and live ingest path
  - phase: 07-alerter-worker-delivery-lifecycle
    provides: alert delivery attempts and worker retry persistence

provides:
  - Live-stack smoke proof that duplicate TradingView resend returns `200` then `409` with one persisted bar row
  - Live-stack smoke proof that a forced failed delivery persists as `retry_pending` and worker retry advances it to `delivered`

affects:
  - 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure

tech-stack:
  added: []
  patterns:
    - "Smoke tests read active Postgres credentials from .env rather than hardcoded local defaults"
    - "Duplicate TradingView proof uses exact timestamp isolation at second resolution to avoid DB collisions across repeated runs"
    - "Worker retry proof is executed against the live Docker stack after rebuilding only alerter and worker"

key-files:
  created:
    - .planning/phases/10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure/10-01-SUMMARY.md
  modified:
    - tests/smoke/test_live_proof_duprejection_workerretry.py

key-decisions:
  - "Duplicate TradingView proof remained on `/bars/tradingview` and verified uniqueness by exact timestamp row count"
  - "Worker retry proof moved away from stub-only assumptions and now relies on the explicit live-mode failure injection added in Plan 03"
  - "Timestamp generation was widened to second-level uniqueness after a live DB collision surfaced during rerun"

patterns-established:
  - "Operational live-proof smoke tests should isolate by timestamp/instrument strongly enough for repeated reruns on a non-empty database"

requirements-completed:
  - LIVEPROOF-01
  - LIVEPROOF-03

duration: 30min
completed: 2026-03-25
---

# Phase 10 Plan 01: Duplicate TradingView Rejection and Worker Retry Summary

**Live smoke proof now demonstrates both duplicate TradingView resend rejection and worker retry after a forced failed delivery against the running Docker stack.**

## Performance

- **Duration:** 30 min
- **Completed:** 2026-03-25
- **Tasks:** 2 of 2
- **Files modified:** 1

## Accomplishments

- Finalized `tests/smoke/test_live_proof_duprejection_workerretry.py` as the Phase 10 live-proof test covering duplicate TradingView resend rejection and worker retry
- Updated the test to read active Postgres credentials from `.env` instead of stale `orbcrt/orbcrt_db` defaults
- Updated the duplicate-proof timestamp generation to second-level uniqueness after a collision surfaced in the live DB
- Verified the worker retry path against the rebuilt live stack with `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=RETRY`

## Verification

- `py -m pytest tests/smoke/test_live_proof_duprejection_workerretry.py -v --tb=short -m smoke` -> 2 passed
- Postgres evidence after the passing run included:
  - duplicate-proof uniqueness check = `1` for the sampled exact timestamp query
  - `MES-RETRY-960cab36|CRT-P8b|1|retry_pending`
  - `MES-RETRY-960cab36|CRT-P8b|2|delivered`

## Issues Encountered

- Initial DB queries in the smoke proof used stale Postgres credentials and failed until the test was aligned with the current `.env`
- A first rerun overlapped the delivery-service rebuild and hit the pre-rebuild code path
- Minute-only timestamp uniqueness caused a duplicate-proof collision on a warm database; switching to second-level timestamps resolved it

## Next Phase Readiness

- LIVEPROOF-01 and LIVEPROOF-03 are now backed by passing live-stack smoke tests and persisted DB evidence
- Phase 10 can be phase-verified together with the CRT-P8b proof from Plan 02

## Self-Check: PASSED

- `tests/smoke/test_live_proof_duprejection_workerretry.py`: PASSED
- Duplicate TradingView proof: PASSED
- Worker retry proof: PASSED

