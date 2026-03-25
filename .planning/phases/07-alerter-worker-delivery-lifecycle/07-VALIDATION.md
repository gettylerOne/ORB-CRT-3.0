---
phase: 07-alerter-worker-delivery-lifecycle
validation_status: ready
generated: 2026-03-24
source: 07-RESEARCH.md
---

# Phase 7 Validation Strategy

## Objective

Define the verification architecture required to prove Phase 7 delivery work without changing upstream alert behavior.

## Validation Dimensions

- Contract clarity: engine→alerter handoff and dedupe policy must be explicit before send/retry code begins.
- Direct delivery proof: alerter unit/integration tests must prove message formatting, provisional CRT labeling, and initial attempt persistence.
- Retry proof: worker tests must prove polling, retry-window enforcement, exponential backoff, and permanent-failure handling.
- FK integrity: delivery attempts must remain traceable back through `alert_event`, `routing_outcome`, `strategy_decision`, `session_snapshot`, and `market_bar`.
- Scope discipline: no strategy/routing changes and no auto-execution behavior may enter Phase 7.

## Required Evidence

- file reads proving the chosen dedupe contract and engine→alerter HTTP contract
- `py -m pytest tests/unit/test_alerter_contract.py tests/unit/test_telegram_formatting.py tests/unit/test_delivery_attempt_persistence.py -v`
- `py -m pytest tests/unit/test_alerter_flow.py tests/unit/test_worker_retry_flow.py -v`
- `py -m pytest tests/smoke/test_alert_delivery_stack.py -v`

## Failure Conditions

- Telegram send path creates alerts independently of surfaced alert records
- CRT messages lose provisional labeling
- Retry policy has no explicit terminal-failure path
- Dedupe across restart/replay is not structurally proven
- FK chain from delivery attempt back to market bar is broken

## Phase Gate

Phase 7 is only verifiable when direct send, retry lifecycle, dedupe behavior, and FK integrity are all proven in unit and stack evidence.
