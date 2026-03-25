---
phase: 14-delivery-trust-and-operator-validation
plan: 02
subsystem: testing
tags: [python, psql, subprocess, argparse, evidence, delivery-verification, telegram]

requires:
  - phase: 07-alerter-worker-delivery-lifecycle
    provides: alert_events and alert_delivery_attempts DB schema with delivery_status values
  - phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
    provides: psql helper pattern and live proof smoke tests that this script formalizes
  - phase: 13-operational-guardrails-and-live-profiles
    provides: TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING env var and live profile contract
provides:
  - scripts/verify_delivery.py operator CLI for DB-backed delivery verdict generation
  - docs/runbooks/evidence/ directory for timestamped Markdown evidence files
  - tests/unit/test_verify_delivery.py — 13 unit tests covering all verdict paths
affects:
  - phase-15-shadow-cutover-validation
  - operator runbooks

tech-stack:
  added: []
  patterns:
    - "Operator verification script pattern: argparse CLI + subprocess psql + evidence file (mirrors parity_verdict.py)"
    - "Pure evaluate_verdict() function for testable verdict logic separate from DB queries"
    - "Timestamped evidence Markdown file generation for audit trail"
    - "TRUSTED SUCCESS / AMBIGUOUS / FAIL verdict enum with structured reasons"

key-files:
  created:
    - scripts/verify_delivery.py
    - docs/runbooks/evidence/.gitkeep
    - tests/unit/test_verify_delivery.py
  modified: []

key-decisions:
  - "Verdict paths: TRUSTED SUCCESS (all 5 checks pass), AMBIGUOUS x2 (retry_pending_within_window, content_mismatch), FAIL x5 (no_alert_found, no_delivery_attempts, duplicate_delivery, retry_window_expired, all_attempts_failed_terminal, duplicate_alert_events)"
  - "Pure function design: evaluate_verdict() takes alert dict + attempts list + dedupe_count — no DB calls — enabling unit testing without Docker"
  - "Evidence file format: timestamped YYYYMMDD-HHMMSS-verify-<instrument>.md in docs/runbooks/evidence/ with full DB row tables and VERDICT line"
  - "Exit codes: 0=TRUSTED SUCCESS, 1=AMBIGUOUS/FAIL, 2=usage error — matches parity_verdict.py pattern"

patterns-established:
  - "Operator CLI tool pattern: argparse + subprocess psql (not asyncpg) for operator-facing DB inspection tools"
  - "Evidence file as durable audit record: all claims cite DB rows, not narrative statements"

requirements-completed: [DELIVERYOPS-01, DELIVERYOPS-02, DELIVERYOPS-03, LIVEOPS-03]

duration: 3min
completed: 2026-03-25
---

# Phase 14 Plan 02: Delivery Verification Script Summary

**Operator CLI (scripts/verify_delivery.py) querying alert_events and alert_delivery_attempts via psql subprocess, evaluating TRUSTED SUCCESS / AMBIGUOUS / FAIL delivery verdicts, generating timestamped Markdown evidence files, with 13 unit tests covering all verdict paths**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-25T20:41:28Z
- **Completed:** 2026-03-25T20:44:36Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Delivery verification CLI script with 8 verdict paths (TRUSTED SUCCESS, 2 AMBIGUOUS, 5 FAIL), psql subprocess queries, and evidence file generation
- Timestamped Markdown evidence files written to docs/runbooks/evidence/ with full DB row tables, duplicate check, content check, and verdict line
- 13 unit tests (all passing) covering all verdict paths without requiring Docker or a live stack

## Task Commits

Each task was committed atomically:

1. **Task 1: Create verify_delivery.py verification script with verdict logic** - `f34f928` (feat)
2. **Task 2: Create unit tests for verdict logic and evidence generation** - `9b27029` (test)

**Plan metadata:** (this commit)

## Files Created/Modified

- `scripts/verify_delivery.py` - Operator CLI tool: argparse, _psql() via subprocess, evaluate_verdict() pure function, generate_evidence_file(), exit codes 0/1/2
- `docs/runbooks/evidence/.gitkeep` - Tracks evidence output directory in git
- `tests/unit/test_verify_delivery.py` - 13 unit tests for all verdict paths and evidence file generation

## Decisions Made

- Pure function design for `evaluate_verdict()`: takes alert dict + attempts list + dedupe_count — no DB side effects — enabling full unit test coverage without Docker
- Evidence file format follows audit record convention from CONTEXT.md: Generated timestamp, Environment, Alert Event ID, Alert Event Evidence table, Delivery Attempt Evidence table, Duplicate Check, Content Check, Checks Summary, VERDICT
- Verdict ordering: check alert exists → check attempts exist → check no duplicate delivery → check delivery status (retry_pending/delivered/terminal) → check content → check dedupe_key uniqueness
- RuntimeError (not assert) on psql failure — operator tool should surface clear error messages

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- DELIVERYOPS-01, DELIVERYOPS-02, DELIVERYOPS-03 satisfied: operator can run `python scripts/verify_delivery.py --alert-event-id <N>` to get a DB-backed verdict
- Evidence files generated at docs/runbooks/evidence/ are the durable audit record
- Phase 15 shadow cutover validation can reference the evidence pattern established here

---
*Phase: 14-delivery-trust-and-operator-validation*
*Completed: 2026-03-25*
