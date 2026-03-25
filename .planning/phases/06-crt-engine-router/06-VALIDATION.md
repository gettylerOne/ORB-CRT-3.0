---
phase: 06-crt-engine-router
validation_status: ready
generated: 2026-03-24
source: 06-RESEARCH.md
---

# Phase 6 Validation Strategy

## Objective

Define the verification architecture required to prove Phase 6 CRT and router work without behavioral drift.

## Validation Dimensions

- Source fidelity: `gsd_handoff/legacy/crt_live_detector.py` and `gsd_handoff/legacy/strategy_router.py` must remain the canonical source inputs.
- Authority clarity: the operator-confirmed parallel router policy must be documented explicitly so conflicting handoff docs do not override it silently.
- Pure evaluator parity: CRT replay tests must prove first-alert timing, non-actionable silence, later-state audit-only behavior, and dedup preservation.
- Persistence linkage: CRT decisions, routing outcomes, and surfaced alert rows must persist with correct foreign keys.
- Stack proof: smoke replay must confirm the chosen router policy and CRT first-alert invariant through the running services.
- Scope discipline: no Telegram send, retry, worker, or execution behavior may enter Phase 6.

## Required Evidence

- file reads showing the operator-confirmed parallel policy in `gsd_handoff/legacy/strategy_router.py` and the conflicting handoff docs
- `py -m pytest tests/unit/test_crt_engine.py -v`
- `py -m pytest tests/unit/test_crt_persistence.py tests/unit/test_router.py tests/unit/test_routing_persistence.py tests/unit/test_alert_event_persistence.py tests/unit/test_crt_ingest_flow.py -v`
- `py -m pytest tests/smoke/test_engine_crt_router_stack.py -v`

## Failure Conditions

- The plan or implementation silently reverts from the operator-confirmed parallel policy to disqualification-gated routing
- The first CRT alert can be surfaced from any state other than `crt_entry_admitted_waiting_progress`
- Any intermediate or later CRT audit state generates a second initial alert
- `routing_outcomes` or `alert_events` rows are missing required foreign-key linkage
- Any Phase 6 path sends Telegram messages or introduces worker/retry behavior

## Phase Gate

Phase 6 is only verifiable when authority choice is explicit, CRT timing is replay-proven, persistence linkage is complete, and the running stack demonstrates the same parallel eligibility and ORB-first precedence behavior.
