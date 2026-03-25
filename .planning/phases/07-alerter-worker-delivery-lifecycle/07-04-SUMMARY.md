# 07-04 Summary

- Added `tests/smoke/test_alert_delivery_stack.py` to prove direct delivery, retry recovery, structural dedupe blocking, and alert-event to market-bar linkage.
- Re-ran existing Phase 5 and Phase 6 smoke coverage to prove delivery wiring did not break ORB or CRT/router behavior.

## Verification

- `py -m pytest tests/smoke/test_alert_delivery_stack.py -v`
- `py -m pytest tests/smoke/test_alert_delivery_stack.py tests/smoke/test_engine_crt_router_stack.py tests/smoke/test_engine_orb_stack.py -v`

## Proven

- Direct CRT deliveries persisted `alert_delivery_attempts` with Telegram-formatted payload text.
- CRT delivered text retained `provisional=true`.
- Retryable failures persisted as `retry_pending`, then worker retry produced a second `delivered` attempt within the configured window.
- Duplicate alert-event insertion on the same `dedupe_key` was structurally blocked by PostgreSQL.
- `alert_delivery_attempts -> alert_events -> market_bars` linkage is present in the running stack.
- Existing Phase 5 and Phase 6 smoke paths still passed after Phase 7 wiring.
