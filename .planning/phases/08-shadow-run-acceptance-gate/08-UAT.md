---
status: complete
phase: 08-shadow-run-acceptance-gate
source: [08-01-SUMMARY.md, 08-02-SUMMARY.md, 08-03-SUMMARY.md]
started: 2026-03-24T23:59:00Z
updated: 2026-03-25T00:30:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Cold Start Smoke Test
expected: docker-compose.shadow.yml present; migration 0004 exists and is additive; services boot with shadow ENV isolation (ENV_PROFILE=shadow, TELEGRAM_MODE=stub, TELEGRAM_BOT_TOKEN="")
result: pass

### 2. Shadow Docker Compose isolation
expected: shadow-engine on port 8012 and shadow-alerter on port 8013 reuse production images with ENV overrides preventing any real Telegram delivery
result: pass

### 3. ShadowComparison ORM + migration 0004
expected: shadow_comparisons table created with uq_shadow_comparisons_bar_run unique constraint; FK to market_bars with ondelete=CASCADE; migration is additive (revises 0003)
result: pass

### 4. Comparator governs critical field set
expected: CRITICAL_COMPARISON_FIELDS contains exactly the 7 routing-determinant fields: orb_eligible, crt_eligible, orb_phase, crt_phase, route_phase, surfaced_strategies, suppression_reason — any divergence on these yields DIVERGE verdict
result: pass

### 5. Replay script (replay_shadow.py)
expected: Async DB-backed runner with --db-url, --session-day, --prod-engine-url, --shadow-engine-url CLI args; uses /ingest/last endpoint for full routing result dict
result: pass

### 6. Acceptance tests A1-A3: session/off-hours governance
expected: Off-hours suppresses both strategies (A1); OR window blocks CRT only (A2); post-session produces silence (A3)
result: pass

### 7. Acceptance tests B1-B3: ORB routing lane contracts
expected: ORB evaluated first and routes when eligible (B1); or_width_invalid specifically enables CRT fallthrough (B2); generic ORB inactivity does NOT enable CRT (B3)
result: pass

### 8. Acceptance tests C1-C5: CRT progression + first alert timing
expected: no_pending_setup produces zero alerts (C1); intermediate states silent (C2); first and only CRT alert fires exactly at phase=crt_entry_admitted_waiting_progress with fired=True (C3); later progress states produce no second alert (C4); no duplicate spam across bars (C5)
result: pass

### 9. Acceptance tests D1-D3: alert payload contracts
expected: ORB alert fields complete and provisional=False (D1); CRT alert provisional=True always (D2); zero delivery when no strategy fires — Telegram delivery-only, no auto-execution (D3)
result: pass

### 10. Acceptance tests E1-E3: persistence/audit structural contracts
expected: FK chain bar→session→strategy→routing→alert verifiable via ORM metadata (E1); suppression columns present (E2); delivery lifecycle columns present (E3)
result: pass

### 11. F1-F5 shadow-run parity acceptance tests
expected: F1-F4 prove MATCH on identical prod/shadow routing dicts across off-hours, OR-window, ORB-invalidation, and CRT-entry scenarios; F5 proves DIVERGE detection on deliberately mismatched route_phase and surfaced_strategies
result: pass

### 12. parity_verdict.py CLI gate
expected: evaluate_verdict() pure function with PASS/FAIL/insufficient_data; min_bars guard defaults to 10 (refuses PASS on empty table); CLI exits 0 on PASS and 1 on FAIL for CI integration
result: pass

## Summary

total: 12
passed: 12
issues: 0
pending: 0
skipped: 0

## Gaps

[none]
