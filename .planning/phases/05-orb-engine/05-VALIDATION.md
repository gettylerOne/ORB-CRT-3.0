---
phase: 05-orb-engine
validation_status: ready
generated: 2026-03-24
source: 05-RESEARCH.md
---

# Phase 5 Validation Strategy

## Objective

Define the verification architecture required to prove Phase 5 ORB work without behavioral drift.

## Validation Dimensions

- Source fidelity: `gsd_handoff/legacy/orb_bot.py` must exist and remain the canonical port source.
- Pure evaluator parity: replay-style unit tests must prove all 10 ORB phases and closed-bar-only handling.
- Persistence linkage: ORB decisions must persist to `strategy_decisions` with `session_snapshot_id` and `market_bar_id`.
- Stack proof: smoke tests must confirm ORB decisions reach PostgreSQL through the running services.
- Scope discipline: no CRT, routing outcomes, alert events, Telegram, or execution behavior may enter Phase 5.

## Required Evidence

- `py -m pytest tests/unit/test_orb_config.py -v`
- `py -m pytest tests/unit/test_orb_engine.py -v`
- `py -m pytest tests/unit/test_orb_persistence.py -v`
- `py -m pytest tests/smoke/test_engine_orb_stack.py -v`
- file reads confirming ORB-only scope in `services/engine/app/orb_engine.py`, `services/engine/app/main.py`, and `services/engine/app/repository.py`

## Failure Conditions

- Missing `gsd_handoff/legacy/orb_bot.py`
- Missing any roadmap ORB phase from replay coverage
- Any Phase 5 code path that introduces CRT, routing outcomes, alert events, Telegram, or execution behavior
- Any ORB persistence row missing strategy name, phase, fired flag, `session_snapshot_id`, or `market_bar_id`

## Phase Gate

Phase 5 is only verifiable when source fidelity, pure evaluator parity, persistence linkage, and stack proof are all present.
