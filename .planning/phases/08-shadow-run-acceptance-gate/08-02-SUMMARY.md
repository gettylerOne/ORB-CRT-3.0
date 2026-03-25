---
phase: 08-shadow-run-acceptance-gate
plan: 02
subsystem: testing
tags: [pytest, acceptance-tests, session-clock, orb-engine, crt-engine, router, persistence, behavioral-contracts]

# Dependency graph
requires:
  - phase: 06-crt-engine-router
    provides: StrategyRouter, OrbDecision, CrtDecision, RouterDecision, SurfacedAlert schemas
  - phase: 04-session-engine
    provides: classify_session, SessionClassification
  - phase: 07-alerter-worker-delivery-lifecycle
    provides: AlertDeliveryAttempt model, AlertEvent model with market_bar_id FK
  - phase: 02-data-layer
    provides: MarketBar, SessionSnapshot, StrategyDecision, RoutingOutcome models

provides:
  - "A1-A3: session/off-hours behavioral contracts proven (off-hours blocks both, OR window blocks CRT, post-session silent)"
  - "B1-B3: ORB routing lane contracts proven (ORB first, or_width_invalid enables CRT, generic inactivity does not)"
  - "C1-C5: CRT progression contracts proven (no-setup silent, intermediate silent, entry admission fires once, later states silent, no duplicate spam)"
  - "D1-D3: alert payload contracts proven (ORB fields complete, CRT provisional=True always, Telegram delivery-only)"
  - "E1-E3: persistence/audit structural contracts proven (FK chain verifiable, suppression columns present, delivery lifecycle columns present)"

affects:
  - 08-shadow-run-acceptance-gate (plan 03 - shadow run execution and parity comparison)
  - any future behavioral regression checking

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Fixture-based acceptance tests with hand-crafted OrbDecision/CrtDecision instances (no live stack required)"
    - "OrbDecision and CrtDecision instantiation requires created_at field (extra='forbid' enforced)"
    - "Persistence contract tests use __table__.columns and .foreign_keys to verify structural invariants without DB connection"

key-files:
  created:
    - tests/unit/test_acceptance_a_session.py
    - tests/unit/test_acceptance_b_orb.py
    - tests/unit/test_acceptance_c_crt.py
    - tests/unit/test_acceptance_d_payload.py
    - tests/unit/test_acceptance_e_persistence.py
  modified: []

key-decisions:
  - "OrbDecision/CrtDecision helpers must include created_at because schemas use extra='forbid'; plan interfaces omitted it but actual schemas require it"
  - "E1-E3 persistence tests introspect SQLAlchemy __table__.columns and foreign_keys directly -- no DB connection needed, contracts proven from ORM metadata alone"

patterns-established:
  - "Acceptance test pattern: WORKSPACE_ROOT + ENGINE_PATH sys.path insert, then from app.xxx import"
  - "Shared model import pattern: sys.path.insert(0, WORKSPACE_ROOT) then from services.shared.db.models import ..."
  - "Each acceptance test class (TestA-TestE) maps exactly to ACCEPTANCE_TEST_CASES.md sections"

requirements-completed:
  - SHADOW-03

# Metrics
duration: 3min
completed: 2026-03-24
---

# Phase 08 Plan 02: Acceptance Test Suite A-E Summary

**17 fixture-based pytest acceptance tests covering session governance, ORB routing, CRT progression, payload contracts, and persistence audit trail -- all green without a live Docker stack**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-24T19:01:43Z
- **Completed:** 2026-03-24T19:04:41Z
- **Tasks:** 2
- **Files modified:** 5

## Accomplishments

- Implemented A1-A3 session/off-hours acceptance tests proving off-hours suppression, OR window CRT blocking, and post-session silence
- Implemented B1-B3 ORB routing tests proving ORB-first evaluation, or_width_invalid CRT enablement, and generic-inactivity non-enablement
- Implemented C1-C5 CRT progression tests proving no-setup silence, intermediate state silence, entry-admission first-alert, later-state silence, and no-duplicate spam
- Implemented D1-D3 payload contract tests proving ORB field completeness, CRT provisional labeling, and Telegram delivery-only boundary
- Implemented E1-E3 persistence tests proving FK chain (bar->session->strategy->routing->alert), suppression columns present, and delivery lifecycle columns present

## Task Commits

Each task was committed atomically:

1. **Task 1: Acceptance tests A1-A3 and B1-B3** - `154e094` (feat)
2. **Task 2: Acceptance tests C1-C5, D1-D3, E1-E3** - `b09a1ec` (feat)

**Plan metadata:** TBD (docs: complete plan)

## Files Created/Modified

- `tests/unit/test_acceptance_a_session.py` - A1-A3 session/off-hours tests using classify_session + StrategyRouter
- `tests/unit/test_acceptance_b_orb.py` - B1-B3 ORB routing lane tests with explicit OrbDecision fixtures
- `tests/unit/test_acceptance_c_crt.py` - C1-C5 CRT lifecycle progression tests (no setup through entry admission to later states)
- `tests/unit/test_acceptance_d_payload.py` - D1-D3 alert payload contract tests (ORB non-provisional, CRT provisional, zero delivery on no-fire)
- `tests/unit/test_acceptance_e_persistence.py` - E1-E3 persistence audit trail tests via SQLAlchemy ORM metadata inspection

## Decisions Made

- `OrbDecision` and `CrtDecision` require `created_at: datetime` in constructors because both schemas use `extra="forbid"`. The plan interfaces omitted this field. All helpers include it.
- E1-E3 persistence tests proved via `__table__.columns` and `.foreign_keys` SQLAlchemy metadata -- no DB connection required, structural invariants verifiable offline.

## Deviations from Plan

None - plan executed exactly as written (one minor adaptation: `created_at` added to all `OrbDecision`/`CrtDecision` fixtures per actual schema requirements, which the plan's simplified interface snippets omitted).

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- All 17 behavioral contracts (A1-A3, B1-B3, C1-C5, D1-D3, E1-E3) are proven green
- Plan 08-03 (shadow run replay and parity comparison) is unblocked
- No blockers or concerns

---
*Phase: 08-shadow-run-acceptance-gate*
*Completed: 2026-03-24*

## Self-Check: PASSED

- FOUND: tests/unit/test_acceptance_a_session.py
- FOUND: tests/unit/test_acceptance_b_orb.py
- FOUND: tests/unit/test_acceptance_c_crt.py
- FOUND: tests/unit/test_acceptance_d_payload.py
- FOUND: tests/unit/test_acceptance_e_persistence.py
- FOUND: .planning/phases/08-shadow-run-acceptance-gate/08-02-SUMMARY.md
- COMMIT 154e094: feat(08-02): acceptance tests A1-A3 and B1-B3 -- verified
- COMMIT b09a1ec: feat(08-02): acceptance tests C1-C5, D1-D3, E1-E3 -- verified
