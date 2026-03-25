---
phase: 08-shadow-run-acceptance-gate
plan: 03
subsystem: testing
tags: [shadow-run, parity, acceptance-tests, pytest, cli, asyncpg]

# Dependency graph
requires:
  - phase: 08-01
    provides: shadow_comparator.py with compare_bar_results(), ShadowComparison DB model
  - phase: 08-02
    provides: A-E acceptance test suite (17 tests across session, ORB, CRT, payload, persistence)
provides:
  - F1-F5 shadow-run parity acceptance tests (TestF_ShadowParity class, 5 tests)
  - scripts/parity_verdict.py standalone CLI operator tool for pre-cutover gate
  - evaluate_verdict() pure function with PASS/FAIL/insufficient_data logic
  - tests/unit/test_parity_verdict.py with 8 verdict unit tests (no DB required)
  - Complete A-F acceptance suite: 43 tests all green
affects: [production-cutover, shadow-deployment, operator-runbooks]

# Tech tracking
tech-stack:
  added: [asyncpg (CLI DB query layer)]
  patterns: [evaluate_verdict pure function separates logic from DB, standalone CLI exits 0/1 for CI integration]

key-files:
  created:
    - tests/unit/test_acceptance_f_parity.py
    - scripts/parity_verdict.py
    - tests/unit/test_parity_verdict.py
  modified: []

key-decisions:
  - "evaluate_verdict() is pure (no DB/asyncpg) - takes list[dict] so it can be unit tested without any infrastructure"
  - "parity_verdict.py CLI exits 0 on PASS and 1 on FAIL - enables CI/CD gate integration"
  - "min_bars guard defaults to 10 - refuses PASS verdict on empty shadow_comparisons table to prevent false confidence"
  - "F1-F4 tests verify MATCH by building identical prod/shadow dicts from the same routing objects - proves comparator correctness against known-good inputs"
  - "F5 uses hand-crafted divergent dicts to prove DIVERGE detection without requiring live system"

patterns-established:
  - "Parity tests use _build_routing_result_dict() helper to construct /ingest/last-style dicts from live engine objects"
  - "Verdict CLI: pure function (evaluate_verdict) + async DB layer (_query_comparisons) + argparse CLI (main)"

requirements-completed: [SHADOW-03, SHADOW-04]

# Metrics
duration: 15min
completed: 2026-03-24
---

# Phase 08 Plan 03: Shadow-Run Parity Tests + Parity Verdict CLI Summary

**F1-F5 shadow-run parity acceptance tests plus standalone parity_verdict.py CLI operator gate: 43-test A-F suite all green, evaluate_verdict() pure function with min-bars guard, CLI exits 0/1 for CI integration**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-03-24T20:09Z
- **Completed:** 2026-03-25T01:10Z
- **Tasks:** 2 of 2 (Task 2 checkpoint:human-verify passed — operator confirmed 43/43 tests green)
- **Files modified:** 3 created, 0 modified

## Accomplishments

- F1-F5 parity acceptance tests prove compare_bar_results() correctly identifies MATCH and DIVERGE outcomes across off-hours, OR-window, ORB-invalidation, CRT-entry-timing, and no-regression scenarios
- scripts/parity_verdict.py is a standalone CLI operator tool with argparse (--db-url, --run-id, --session-day, --min-bars), asyncpg DB layer, and evaluate_verdict() pure logic function
- evaluate_verdict() implements PASS/FAIL/insufficient_data with min_bars guard - refuses PASS on empty table
- 8 unit tests in test_parity_verdict.py cover all verdict branches without requiring DB connectivity
- Full A-F acceptance suite: 43 tests pass in 0.60s with zero failures

## Task Commits

1. **Task 1: F1-F5 parity acceptance tests + parity verdict script + verdict unit tests** - `12735d2` (feat)
2. **Task 2: Full A-F acceptance suite verification** - operator confirmed 43/43 tests passed (A1-A3, B1-B3, C1-C5, D1-D3, E1-E3, F1-F5, shadow comparator x12, parity verdict x8), 0 failures

## Files Created/Modified

- `tests/unit/test_acceptance_f_parity.py` - TestF_ShadowParity class with F1-F5 acceptance tests using compare_bar_results() against identical and intentionally divergent routing result dicts
- `scripts/parity_verdict.py` - Standalone CLI: evaluate_verdict() pure function + asyncpg _query_comparisons() + argparse main() with --db-url, --run-id, --session-day, --min-bars
- `tests/unit/test_parity_verdict.py` - 8 unit tests for evaluate_verdict() covering PASS, FAIL-divergence, FAIL-empty, FAIL-insufficient-bars, exact-min-bars, divergent-bar-summaries, non-critical-only, multiple-divergences

## Decisions Made

- evaluate_verdict() is pure (no DB/asyncpg) - takes list[dict] so it can be unit tested without any infrastructure
- CLI exits 0 on PASS and 1 on FAIL - enables CI/CD gate integration and operator scripting
- min_bars guard defaults to 10 - refuses PASS verdict on empty shadow_comparisons table to prevent false confidence on untested deployments
- F1-F4 tests verify MATCH by building identical prod/shadow dicts from the same routing objects - this is the correct test pattern: prove the comparator works on known-good inputs, not that the engine produces specific outputs
- F5 uses hand-crafted divergent dicts (route_phase and surfaced_strategies deliberately mismatched) to prove DIVERGE detection is working

## Deviations from Plan

None - plan executed exactly as written. All three files were pre-created during the prior session and committed at `12735d2`. Tests verified green on execution.

## Issues Encountered

5 pre-existing failures in test_crt_persistence.py, test_orb_persistence.py, test_routing_persistence.py, and test_session_persistence.py require a live PostgreSQL connection (ConnectionRefusedError). These are out-of-scope pre-existing issues - they existed before Phase 8 and are unrelated to shadow-run parity work. All 43 acceptance and shadow tests pass cleanly.

## User Setup Required

None - no external service configuration required for tests. The parity_verdict.py CLI requires --db-url at runtime, but this is an operator parameter, not test infrastructure.

## Next Phase Readiness

- Full A-F acceptance suite (43 tests) complete and green — operator-verified 2026-03-24
- Phase 8 SHADOW-01 through SHADOW-04 requirements all addressed and closed
- Shadow Docker Compose override (docker-compose.shadow.yml) is ready for operator deployment
- parity_verdict.py is ready for operator use with any PostgreSQL connection string
- Phase 8 is complete. All 8 phases of the ORB-CRT 3.0 rebuild are done.

## Self-Check: PASSED

- `tests/unit/test_acceptance_f_parity.py` - FOUND (tracked in git, committed at 12735d2)
- `scripts/parity_verdict.py` - FOUND (tracked in git, committed at 12735d2)
- `tests/unit/test_parity_verdict.py` - FOUND (tracked in git, committed at 12735d2)
- Commit 12735d2 - FOUND (`git log --oneline -5` confirms)
- 43 acceptance + shadow tests pass (pytest confirmed 0.60s, 43 passed)

---
*Phase: 08-shadow-run-acceptance-gate*
*Completed: 2026-03-24*
