---
phase: 14-delivery-trust-and-operator-validation
plan: 01
subsystem: docs
tags: [runbooks, operator, telegram, delivery, retry, docker-compose, postgres]

requires:
  - phase: 13-operational-guardrails-and-live-profiles
    provides: live profile contract (TELEGRAM_MODE enforcement, TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING verification-only control)
  - phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
    provides: smoke test artifacts and live proof procedures that runbooks formalize

provides:
  - Seven operator-facing runbooks in docs/runbooks/ covering all safe operational procedures
  - Copy-pasteable commands for startup, health verification, delivery verification, retry investigation, forced-failure check, safe restart, and rollback
  - Runbook 03 references scripts/verify_delivery.py as primary verification path (script created in plan 02)
  - Runbook 04 documents the full delivery state machine with interpretation guide
  - Runbook 05 documents the 10-step forced-failure procedure with TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING reset

affects:
  - 14-02 (verify_delivery.py script — referenced by runbook 03 and 05)
  - 15-shadow-cutover-validation (may reference these runbooks for shadow cutover procedures)

tech-stack:
  added: []
  patterns:
    - "Seven-section runbook format: Purpose, Prerequisites, Exact Commands, Expected Good Output, Failure Signs, Troubleshooting Steps, Rollback / Safe-Stop Steps"
    - "Multi-option command structure in runbooks (Option A / B / C) for graduated intervention levels"
    - "Delivery state machine documented: delivered | retry_pending | failed_terminal with backoff formula"

key-files:
  created:
    - docs/runbooks/01-startup.md
    - docs/runbooks/02-health-verification.md
    - docs/runbooks/03-telegram-delivery-verification.md
    - docs/runbooks/04-retry-duplicate-investigation.md
    - docs/runbooks/05-forced-failure-check.md
    - docs/runbooks/06-safe-restart.md
    - docs/runbooks/07-rollback-disable-delivery.md
  modified: []

key-decisions:
  - "Runbooks placed in docs/runbooks/ (operator-accessible, separate from .planning/ artifacts)"
  - "verify_delivery.py is the primary verification path; psql queries are documented fallback only"
  - "Forced-failure procedure requires TELEGRAM_MODE=stub — real Telegram failure is not the documented path"
  - "Runbook 05 includes explicit Step 10 reset of TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING to prevent live sessions being silently affected"

patterns-established:
  - "Runbook 04 backoff formula: next_attempt_at = attempted_at + WORKER_BASE_BACKOFF_SECONDS * 2^(attempt_number - 1)"
  - "Time-shift pattern for forced-failure testing: UPDATE attempted_at - interval '60 seconds' to satisfy backoff window"
  - "All runbooks reference the prior runbook in prerequisites chain (01 → 02 → 03)"

requirements-completed:
  - LIVEOPS-03

duration: 6min
completed: 2026-03-25
---

# Phase 14 Plan 01: Operator Runbooks Summary

**Seven Markdown runbooks in docs/runbooks/ covering every safe operational procedure for the ORB-CRT live stack, with copy-pasteable commands and a documented delivery state machine interpretation guide**

## Performance

- **Duration:** 6 min
- **Started:** 2026-03-25T20:41:28Z
- **Completed:** 2026-03-25T20:47:16Z
- **Tasks:** 2
- **Files modified:** 7 created

## Accomplishments

- Created seven operator runbooks with all seven required sections each (Purpose, Prerequisites, Exact Commands, Expected Good Output, Failure Signs, Troubleshooting Steps, Rollback / Safe-Stop Steps)
- Runbooks cover the full operational lifecycle: startup → health check → delivery verification → retry investigation → forced-failure check → safe restart → rollback/disable-delivery
- Runbook 04 includes a complete delivery state machine interpretation guide with the backoff formula and dedupe constraint explanation

## Task Commits

Each task was committed atomically:

1. **Task 1: Create operational runbooks (startup, health, safe-restart, rollback)** - `4cf37ad` (feat)
2. **Task 2: Create delivery-focused runbooks (delivery verification, retry investigation, forced failure)** - `b68e7ad` (feat)

**Plan metadata:** (docs commit — see below)

## Files Created/Modified

- `docs/runbooks/01-startup.md` - Cold-start procedure with env profile validation, build, and migration wait
- `docs/runbooks/02-health-verification.md` - Health and ready endpoint checks for all four services (8001–8004)
- `docs/runbooks/03-telegram-delivery-verification.md` - verify_delivery.py primary path with psql fallback; DELIVERY VERDICT taxonomy
- `docs/runbooks/04-retry-duplicate-investigation.md` - Delivery state machine guide: delivered/retry_pending/failed_terminal; dedupe check queries
- `docs/runbooks/05-forced-failure-check.md` - 10-step forced-failure procedure with TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING reset (Step 10)
- `docs/runbooks/06-safe-restart.md` - Single-service, delivery-only, and full rebuild restart options with PostgreSQL persistence note
- `docs/runbooks/07-rollback-disable-delivery.md` - Stop delivery (Option A), stop all (Option B), stub-mode switch (Option C) with recovery steps

## Decisions Made

- Placed runbooks in `docs/runbooks/` (not `.planning/runbooks/`) for operator accessibility separate from planning artifacts
- `scripts/verify_delivery.py` is the primary verification path; raw psql is documented as fallback only
- Forced-failure procedure requires `TELEGRAM_MODE=stub` — never requires live Telegram failure as the normal verification path
- Runbook 05 Step 10 includes an explicit reset of `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=` (empty) to prevent live sessions from being silently affected by a leftover verification-only env var

## Deviations from Plan

None — plan executed exactly as written. All seven runbooks produced with all required sections and acceptance criteria content.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required. All runbooks reference existing `.env` settings documented in `.env.example`.

## Next Phase Readiness

- LIVEOPS-03 satisfied: operator-facing runbooks define safe procedures without ad hoc tribal knowledge
- Plan 14-02 should create `scripts/verify_delivery.py` — referenced by runbooks 03 and 05 as the primary delivery verification path
- Plan 14-03 (if applicable) can reference these runbooks for any additional operator procedures

---
*Phase: 14-delivery-trust-and-operator-validation*
*Completed: 2026-03-25*
