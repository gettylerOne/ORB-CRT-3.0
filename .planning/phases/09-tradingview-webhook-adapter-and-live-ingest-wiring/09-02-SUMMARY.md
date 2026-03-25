---
phase: 09-tradingview-webhook-adapter-and-live-ingest-wiring
plan: "02"
subsystem: ingestor-tests
tags: [testing, tradingview, adapter, unit-tests, env-config]
dependency_graph:
  requires: [09-01]
  provides: [TV-ADAPT-05, TV-ADAPT-06]
  affects: [ingestor]
tech_stack:
  added: []
  patterns: [pytest-fixture-module-reload, starlette-testclient-with-mocks]
key_files:
  created:
    - tests/unit/test_tv_adapter.py
  modified:
    - .env.example
decisions:
  - "Tests use ingestor_app fixture with ALLOWED_SYMBOL=MES1! env var to match production default"
  - "major_news string coercion proven by capturing persist_market_bar argument via side_effect"
  - "ts_fallback_to_utc_now test verifies pipeline succeeds without mocking datetime (UTC now is valid ISO)"
metrics:
  duration: "2min"
  completed: "2026-03-25"
  tasks_completed: 2
  files_modified: 2
---

# Phase 09 Plan 02: TradingView Adapter Unit Tests and .env.example Update Summary

**One-liner:** 14 unit tests prove TradingView adapter faithfully ports legacy bridge behavior — parse_bool truthy set, symbol suffix strip, 400/409/422 rejection paths, and ts/time/utc-now fallback chain.

## Tasks Completed

| Task | Name | Commit | Files |
|------|------|--------|-------|
| 1 | Unit tests for TradingView adapter endpoint | 3e5644f | tests/unit/test_tv_adapter.py |
| 2 | Update .env.example with live credential placeholders | 2f6f960 | .env.example |

## What Was Built

### Task 1: TradingView Adapter Unit Tests (TDD)

Created `tests/unit/test_tv_adapter.py` with 14 tests covering all behavioral requirements:

**Pure function tests (5):**
- `test_parse_bool_truthy` — all 11 legacy truthy values (True, "1", "true", "TRUE", "True", "yes", "YES", "y", "Y", "on", "ON") return True
- `test_parse_bool_falsy` — all 9 falsy values (False, None, "0", "false", "no", "n", "off", "", "random") return False
- `test_derive_instrument_strips_suffix` — MES1!/ES1!/NQ1!/MES12! → MES/ES/NQ/MES
- `test_derive_instrument_plain_symbol` — MES/ES pass through unchanged
- `test_derive_instrument_whitespace` — " MES1! " strips and derives to MES

**Endpoint tests (9):**
- `test_valid_tv_payload_returns_200` — full valid payload returns 200 with `{"status": "accepted", "raw_bar_id": 42}`
- `test_symbol_mismatch_returns_400` — NQ1! when ALLOWED_SYMBOL=MES1! returns 400 with "Unexpected symbol" detail
- `test_missing_symbol_uses_allowed_symbol` — omitted symbol derives from ALLOWED_SYMBOL config
- `test_ts_fallback_to_time_field` — absent ts with time field accepted, persist called
- `test_ts_fallback_to_utc_now` — absent ts and time accepted, persist called (uses datetime.now UTC)
- `test_extra_fields_ignored` — volume/exchange/session extra fields → 200, not 422
- `test_missing_required_ohlcv_returns_422` — absent open field → 422
- `test_major_news_string_truthy` — major_news="yes" coerces to True in NormalizedBar
- `test_duplicate_bar_returns_409` — persist returns duplicate=True → 409 response

All tests use the exact fixture pattern from `test_ingestor_validation.py`: module reload via `_reset_app_modules()`, sys.path manipulation, monkeypatching env vars.

### Task 2: .env.example Update

Added `ALLOWED_SYMBOL=MES1!` under a new `# TradingView webhook adapter` section between `ALERTER_BASE_URL` and the Telegram block. Updated the Telegram section comment to note live operation requirements.

Final structure of `.env.example`:
1. ENV_PROFILE=dev (with dev/test/shadow/live comment)
2. PostgreSQL connection vars
3. DATABASE_URL, DATABASE_URL_SYNC
4. LOG_LEVEL
5. ENGINE_BASE_URL, ALERTER_BASE_URL
6. ALLOWED_SYMBOL=MES1! (new)
7. TELEGRAM_MODE=stub (with live operation comment)
8. TELEGRAM_BOT_TOKEN=, TELEGRAM_CHAT_ID=
9. Worker retry controls

## Verification Results

```
14 passed in 0.96s
```

- `python -m pytest tests/unit/test_tv_adapter.py -v` — 14/14 passed
- `.env.example` contains ALLOWED_SYMBOL=MES1!
- `.env.example` contains TELEGRAM_MODE=stub with live comment
- No real credentials in any committed file

## Deviations from Plan

None — plan executed exactly as written.

The implementation from Plan 09-01 was complete; all 14 tests went GREEN immediately on first run. This is expected since 09-01 built the implementation and 09-02 adds the verification test suite.

## Self-Check: PASSED

- tests/unit/test_tv_adapter.py: FOUND
- .env.example: FOUND (ALLOWED_SYMBOL present)
- Commit 3e5644f: FOUND
- Commit 2f6f960: FOUND
