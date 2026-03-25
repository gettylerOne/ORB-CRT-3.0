# Phase 06-04 Summary

## Outcome

Wave 4 completed for stack-level PostgreSQL proof.

- Added `tests/smoke/test_engine_crt_router_stack.py`.
- Proved off-hours CRT blocking and OR-window CRT blocking through the running services.
- Proved parallel ORB/CRT eligibility during `eligible_trade_window`.
- Proved CRT surfaced its first alert at `crt_entry_admitted_waiting_progress`.
- Re-ran the existing ORB smoke test and adapted its query to remain ORB-only in the now multi-strategy `strategy_decisions` table.

## Files Changed

- `tests/smoke/test_engine_crt_router_stack.py`
- `tests/smoke/test_engine_orb_stack.py`

## Verification

### Passed

- `docker compose up --build --wait`
- `py -m pytest tests/smoke/test_engine_crt_router_stack.py -v`
- `py -m pytest tests/smoke/test_engine_crt_router_stack.py tests/smoke/test_engine_orb_stack.py -v`

## Notes

- The first Phase 6 smoke attempt exposed a real replay-design gap: CRT state only advanced during eligible-trade-window bars, so the smoke fixture was moved fully in-window.
- The second regression issue was test-side, not runtime: the ORB smoke query had to be narrowed to `strategy_name = 'ORB'` after Phase 6 introduced CRT rows into `strategy_decisions`.
