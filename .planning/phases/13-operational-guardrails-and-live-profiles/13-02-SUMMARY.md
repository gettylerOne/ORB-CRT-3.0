---
phase: 13-operational-guardrails-and-live-profiles
plan: 02
status: complete
---

# 13-02 Summary — Governance Guardrails

## What Was Done

Added `tests/unit/test_governance_guardrails.py` — a dedicated guardrail test file
that explicitly names and protects the fixed v1 governance invariants at the
live routing boundary.

## Governance Invariants Now Explicitly Tested

### Invariant 1: ORB-first / CRT-secondary precedence
- `test_orb_precedence_lower_than_crt_when_both_fire`
  Asserts ORB.precedence=1, CRT.precedence=2, ORB surfaces before CRT-P8b.

### Invariant 2: CRT routing boundary — must not surface outside eligible window
**New coverage not present in prior tests:**
- `test_crt_blocked_by_router_outside_eligible_window_even_when_engine_fired`
  The CRT engine internally fires (fired=True), but eligible_trade_window=False.
  The router must not surface the alert. Previously tests only passed fired=False.
- `test_crt_blocked_by_router_in_or_window_even_when_engine_fired`
  Same for the OR window phase.
- `test_orb_blocked_outside_eligible_window_even_when_engine_fired`
  Mirror test for ORB symmetry.

### Invariant 3: CRT-only surfacing preserves correct precedence
- `test_crt_surfaces_alone_with_correct_precedence_2`
  When only CRT fires (ORB did not), CRT still gets precedence=2 and
  route_phase="crt_alert_fired".

### Invariant 4: No blending
- `test_no_blending_strategies_are_independent_signals`
  When both fire, two distinct alerts exist with distinct alert_ids and strategy names.

## Test Results

All 6 new guardrail tests pass. Total governance-related tests passing: 15 / 15
(includes test_router.py, test_phase6_authority_contract.py, test_crt_engine.py).

## Acceptance Criteria Met

- [x] At least one governance-sensitive live-path behavior protected more explicitly
      than before: the "engine fired but window closed" edge case is now explicitly
      tested for both ORB and CRT.
- [x] Tests clearly tie back to ORB-first/CRT-secondary and first CRT alert timing.
- [x] No new strategy behavior introduced.

## Requirements Addressed

- LIVEOPS-02: governance drift is now detectable via explicit named invariant tests.
