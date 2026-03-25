---
phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
plan: "03"
subsystem: delivery
tags: [gap-closure, live-proof, telegram, worker-retry, pytest, docker]

requires:
  - phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
    provides: duplicate TradingView rejection proof and CRT-P8b live alert proof

provides:
  - Explicit live-mode delivery failure injection keyed by `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING`
  - Updated smoke proof for duplicate TradingView resend rejection plus worker retry after forced failed delivery
  - Live-stack evidence that attempt 1 persists as `retry_pending` and worker retry creates attempt 2 as `delivered`

affects:
  - 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure

tech-stack:
  added: []
  patterns:
    - "Verification-only delivery failure injection remains opt-in and additive; live Telegram mode stays unchanged unless the configured instrument substring matches"
    - "Smoke tests read active Postgres credentials from .env instead of stale hardcoded values"
    - "Live retry proof rebuilds only alerter and worker after env/config changes"

key-files:
  created:
    - .planning/phases/10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure/10-03-SUMMARY.md
  modified:
    - services/shared/delivery/telegram.py
    - services/alerter/app/config.py
    - services/worker/app/config.py
    - services/alerter/app/delivery.py
    - services/worker/app/delivery.py
    - .env
    - .env.example
    - tests/smoke/test_live_proof_duprejection_workerretry.py

key-decisions:
  - "Added a verification-only forced transient failure hook ahead of stub/live branching so LIVEPROOF-03 can be proved while TELEGRAM_MODE remains live"
  - "Used TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=RETRY in .env for the live proof instead of repurposing stub-only RETRY behavior"
  - "Expanded duplicate-proof timestamp generation to second-level uniqueness after a minute-level collision surfaced in the live DB"

patterns-established:
  - "Operational smoke proofs that query Postgres should avoid hardcoded local DB credentials and should isolate timestamps/instruments strongly enough for repeated runs"

requirements-completed:
  - LIVEPROOF-03

duration: 35min
completed: 2026-03-25
---

# Phase 10 Plan 03: Live-Mode Worker Retry Gap Closure Summary

**Added a narrow, opt-in delivery failure injection hook that works in `TELEGRAM_MODE=live`, then proved the full Phase 10 smoke file passes against the running Docker stack.**

## Performance

- **Duration:** 35 min
- **Completed:** 2026-03-25
- **Tasks:** 3 of 3
- **Files modified:** 8

## Accomplishments

- Added `telegram_force_retry_instrument_substring` to alerter and worker settings and threaded it into `TelegramConfig`
- Added a controlled transient failure branch in [telegram.py](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\shared\delivery\telegram.py) that raises `RuntimeError("forced transient failure for live-proof retry verification")` on attempt 1 for matching instruments
- Documented the verification-only env control in [.env.example](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\.env.example) and enabled it in [.env](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\.env) with `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=RETRY`
- Updated [test_live_proof_duprejection_workerretry.py](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\tests\smoke\test_live_proof_duprejection_workerretry.py) to require the live retry env control and widened duplicate-proof timestamp uniqueness to seconds
- Rebuilt `alerter` and `worker`, then ran `py -m pytest tests/smoke/test_live_proof_duprejection_workerretry.py -v --tb=short -m smoke` successfully

## Verification

- `py -m pytest tests/unit/test_telegram_formatting.py tests/unit/test_worker_retry_flow.py -q` -> passed
- `py -m pytest tests/smoke/test_live_proof_duprejection_workerretry.py -v --tb=short -m smoke` -> 2 passed
- Direct runtime check inside the rebuilt alerter container raised `forced transient failure for live-proof retry verification` for `MES-RETRY-TEST` at attempt 1

## DB Evidence

- Latest retry rows from Postgres after the passing live proof:
  - `MES-RETRY-960cab36|CRT-P8b|1|retry_pending`
  - `MES-RETRY-960cab36|CRT-P8b|2|delivered`
- Duplicate-proof uniqueness check returned `1` for the sampled exact timestamp query used in verification

## Issues Encountered

- The first smoke rerun happened in parallel with the container rebuild, so it still hit the pre-rebuild delivery path and showed `delivered` on attempt 1
- After the rebuild completed, the duplicate-proof test exposed a timestamp collision because it only randomized to minute resolution; switching to second-level uniqueness resolved it

## Next Phase Readiness

- Phase 10 live-proof gaps now have current evidence for duplicate TradingView rejection, CRT-P8b live alert path, and worker retry after forced failed delivery
- Tracking artifacts such as ROADMAP/STATE/verification are still stale relative to the real Phase 10 execution state and may need reconciliation before phase closure

## Self-Check: PASSED

- Forced live-mode retry hook present in delivery code
- Smoke proof references `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING`
- Rebuilt live stack exercised `retry_pending -> delivered`
- `tests/smoke/test_live_proof_duprejection_workerretry.py`: PASSED
