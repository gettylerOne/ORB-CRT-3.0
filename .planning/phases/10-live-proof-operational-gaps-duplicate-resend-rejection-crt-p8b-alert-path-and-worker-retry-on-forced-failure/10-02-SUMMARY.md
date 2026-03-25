---
phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
plan: "02"
subsystem: testing
tags: [smoke-test, crt, pytest, postgresql, docker, live-stack]

requires:
  - phase: 07-alerter-worker-delivery-lifecycle
    provides: alert_events + alert_delivery_attempts with provisional flag and Telegram stub delivery
  - phase: 06-crt-engine-router
    provides: CrtEngine.on_bar producing crt_entry_admitted_waiting_progress phase + router surfacing CRT-P8b provisional alert

provides:
  - Live-stack smoke test that proves the CRT-P8b alert fires at crt_entry_admitted_waiting_progress with provisional=true
  - End-to-end proof: ingestor -> engine -> CRT evaluation -> routing -> alert persistence -> delivery text

affects:
  - 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure

tech-stack:
  added: []
  patterns:
    - "Smoke test uses unique uuid instrument per run to avoid cross-test data collision"
    - "2026-03-25 dates used (vs 2026-03-24 in Phase 7) to avoid collision with existing smoke data"
    - "Four-layer DB verification: alert_events (strategy+provisional), routing_outcomes (crt_phase), count dedupe check, delivery sent_text content"

key-files:
  created:
    - tests/smoke/test_live_proof_crt_p8b_alert_path.py
  modified: []

key-decisions:
  - "Uses 2026-03-25 bar timestamps to avoid colliding with Phase 7 smoke data which used 2026-03-24"
  - "Four DB assertions cover the full CRT-P8b alert path: alert fired, phase correct, no duplicates, delivery text contains provisional label"

patterns-established:
  - "Live-proof smoke tests assert 4 distinct DB facts per scenario for completeness"

requirements-completed:
  - LIVEPROOF-02

duration: 5min
completed: 2026-03-25
---

# Phase 10 Plan 02: CRT-P8b Live Alert Path Smoke Test Summary

**Smoke test proves 10-bar sequence through live Docker stack fires exactly one provisional CRT-P8b alert at `crt_entry_admitted_waiting_progress` with delivery message containing `provisional=true`**

## Performance

- **Duration:** 5 min
- **Started:** 2026-03-25T15:46:18Z
- **Completed:** 2026-03-25T15:51:00Z
- **Tasks:** 2 of 2
- **Files modified:** 1

## Accomplishments

- Wrote `tests/smoke/test_live_proof_crt_p8b_alert_path.py` proving the CRT-P8b live alert path
- Test uses unique instrument per run (uuid suffix) to prevent cross-test collisions
- Four DB assertions verify the complete alert path: alert fired with provisional=true, routing phase is crt_entry_admitted_waiting_progress, exactly 1 alert (no duplicates), delivery sent_text contains provisional=true label
- Uses 2026-03-25 bar dates to avoid data collision with Phase 7 smoke tests (which used 2026-03-24)

## Task Commits

Each task was committed atomically:

1. **Task 1: Write CRT-P8b live alert path smoke test** - `050941f` (feat)
2. **Task 2: Run CRT-P8b smoke test against live stack** - completed during Phase 10 live verification

**Plan metadata:** verification evidence captured in `10-UAT.md`

## Files Created/Modified

- `tests/smoke/test_live_proof_crt_p8b_alert_path.py` - Live-stack smoke test: CRT-P8b alert path proof from ingestor through delivery

## Decisions Made

- Used 2026-03-25 bar timestamps (vs 2026-03-24 in Phase 7) to avoid colliding with existing smoke data in the DB
- Four DB assertions chosen to cover the full CRT-P8b alert path end-to-end: alert_events (strategy + provisional), routing_outcomes (crt_phase), count (no duplicates), alert_delivery_attempts (sent_text provisional label)

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- CRT-P8b live alert path is now verified alongside the other Phase 10 live-proof outcomes in `10-UAT.md`
- The remaining closure work is tracking reconciliation, not technical proof

---
*Phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure*
*Completed: 2026-03-25*

## Self-Check: PASSED

- `tests/smoke/test_live_proof_crt_p8b_alert_path.py`: FOUND
- Commit `050941f`: FOUND
