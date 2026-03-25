---
phase: 08-shadow-run-acceptance-gate
plan: 01
subsystem: infra
tags: [docker-compose, alembic, migration, shadow-run, comparator, asyncpg, httpx]

# Dependency graph
requires:
  - phase: 07-alerter-worker-delivery-lifecycle
    provides: alert delivery pipeline and full ingest stack (engine, alerter, worker)
  - phase: 02-data-layer
    provides: market_bars table and ORM base that ShadowComparison FKs into
provides:
  - docker-compose.shadow.yml with shadow-engine (8012) and shadow-alerter (8013) services
  - ShadowComparison ORM model with uq_shadow_comparisons_bar_run constraint
  - Alembic migration 0004 creating shadow_comparisons table
  - shadow_comparator.py pure comparator with CRITICAL_COMPARISON_FIELDS, compare_bar_results()
  - scripts/replay_shadow.py DB-backed async replay runner
  - 24 unit tests covering shadow config and comparator behavior
affects:
  - 08-02 (acceptance tests will import compare_bar_results and use shadow services)
  - 08-03 (parity verdict report reads shadow_comparisons table)

# Tech tracking
tech-stack:
  added: [pyyaml (test fixture only), asyncpg (replay script), httpx (replay script)]
  patterns:
    - Docker Compose override pattern (docker-compose -f base -f shadow) for shadow services
    - Pure comparator dataclass pattern (no I/O, takes plain dicts, returns dataclass)
    - TDD RED-GREEN approach for config and comparator tests

key-files:
  created:
    - docker-compose.shadow.yml
    - services/migrations/alembic/versions/2026_03_24_2330-0004_phase_8_shadow_comparisons.py
    - services/engine/app/shadow_comparator.py
    - scripts/replay_shadow.py
    - tests/unit/test_shadow_config.py
    - tests/unit/test_shadow_comparator.py
  modified:
    - services/shared/db/models.py (ShadowComparison model appended after AlertDeliveryAttempt)

key-decisions:
  - "Shadow services use Docker Compose override (-f base -f shadow) reusing production images with ENV_PROFILE=shadow and TELEGRAM_MODE=stub to prevent accidental real alerts"
  - "TELEGRAM_BOT_TOKEN is forced to empty string in shadow-alerter override to prevent credential reuse from .env"
  - "ShadowComparison FK uses ondelete=CASCADE so bar deletes clean up comparison records automatically"
  - "compare_bar_results() is pure (no DB, no HTTP) to enable isolated unit testing and separation from replay I/O"
  - "CRITICAL_COMPARISON_FIELDS covers the 7 routing-determinant fields; non-critical fields (alert_id, surfaced_at, decision_payload) are tracked but do not affect verdict"

patterns-established:
  - "Shadow comparator pattern: pure function takes (raw_bar_id, session_day, run_id, prod_dict, shadow_dict) returns ShadowComparisonResult dataclass"
  - "replay_shadow.py uses /ingest/last endpoint (not /ingest response) to get the full routing result dict with orb_phase, crt_phase, etc."

requirements-completed: [SHADOW-01, SHADOW-02]

# Metrics
duration: 15min
completed: 2026-03-24
---

# Phase 8 Plan 01: Shadow Infrastructure Summary

**Docker Compose shadow override (ports 8012/8013), ShadowComparison ORM model + migration 0004, pure compare_bar_results() comparator with 7 critical fields, and DB-backed async replay script**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-03-24T23:50:00Z
- **Completed:** 2026-03-24T23:59:00Z
- **Tasks:** 2
- **Files modified:** 7

## Accomplishments

- Shadow Docker Compose override defines shadow-engine and shadow-alerter services that reuse production images with isolation ENV (`ENV_PROFILE=shadow`, `TELEGRAM_MODE=stub`, `TELEGRAM_BOT_TOKEN=""`)
- ShadowComparison ORM model and additive Alembic migration 0004 establish the persistence layer for comparison records with unique constraint on (raw_bar_id, run_id)
- Pure `compare_bar_results()` comparator correctly classifies MATCH vs DIVERGE across all 7 critical routing fields, with separate tracking of non-critical field differences
- `scripts/replay_shadow.py` provides the async DB-backed replay mechanism to feed market_bars to both engines and persist results

## Task Commits

Each task was committed atomically:

1. **Task 1: Shadow infrastructure -- docker-compose.shadow.yml, ShadowComparison model, Alembic migration** - `f64aede` (feat)
2. **Task 2: Shadow comparator module + replay script + comparator unit tests** - `e1227c3` (feat)

_Note: Both tasks used TDD (RED test commit + GREEN implementation commit combined for brevity)_

## Files Created/Modified

- `docker-compose.shadow.yml` - Shadow service definitions (shadow-engine port 8012, shadow-alerter port 8013)
- `services/shared/db/models.py` - ShadowComparison model appended with uq_shadow_comparisons_bar_run constraint
- `services/migrations/alembic/versions/2026_03_24_2330-0004_phase_8_shadow_comparisons.py` - Additive migration creating shadow_comparisons table, revises 0003
- `services/engine/app/shadow_comparator.py` - Pure comparator: CRITICAL_COMPARISON_FIELDS, FieldDivergence, ShadowComparisonResult, compare_bar_results()
- `scripts/replay_shadow.py` - Async replay runner with --db-url, --session-day, --prod-engine-url, --shadow-engine-url CLI args
- `tests/unit/test_shadow_config.py` - 11 tests verifying docker-compose.shadow.yml structure and env enforcement
- `tests/unit/test_shadow_comparator.py` - 13 tests covering all MATCH/DIVERGE scenarios across critical fields

## Decisions Made

- Shadow services use Docker Compose override pattern reusing production images. This avoids separate image builds and ensures shadow behavior is identical to production except for ENV overrides.
- `TELEGRAM_BOT_TOKEN: ""` is explicit in the override even though `.env` may contain a real token -- the override takes precedence to prevent accidental delivery.
- `compare_bar_results()` is pure (no DB, no HTTP) to keep it easily testable and reusable. The replay script handles all I/O separately.
- `/ingest/last` endpoint (not the `/ingest` POST response) is used by the replay script because it carries the full routing dict including `orb_phase`, `crt_phase`, `surfaced_strategies`, `suppression_reason` needed by the comparator.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

- `pyyaml` was not installed in the test Python environment; installed it with pip before running test_shadow_config.py (Rule 3 - blocking). No source files modified.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- Shadow Docker Compose override is ready for `docker-compose -f docker-compose.yml -f docker-compose.shadow.yml up`
- Migration 0004 is ready for `alembic upgrade head` (additive, no existing data impact)
- Comparator is ready for Phase 08-02 acceptance tests to import and use
- Replay script is ready for Phase 08-02/03 to drive the shadow run against historical bars

## Self-Check: PASSED

All 7 created/modified files confirmed present on disk. Both task commits (f64aede, e1227c3) confirmed in git log. 24/24 unit tests pass.

---
*Phase: 08-shadow-run-acceptance-gate*
*Completed: 2026-03-24*
