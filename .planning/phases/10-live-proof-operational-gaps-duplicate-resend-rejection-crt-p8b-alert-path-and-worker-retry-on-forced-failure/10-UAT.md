---
status: complete
phase: 10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure
source:
  - 10-01-SUMMARY.md
  - 10-02-SUMMARY.md
  - 10-03-SUMMARY.md
started: 2026-03-25T16:20:00Z
updated: 2026-03-25T16:20:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Duplicate TradingView resend rejection
expected: Sending the same TradingView webhook payload twice to `POST /bars/tradingview` returns accepted on the first send, duplicate on the second send, and persists exactly one matching `market_bars` row for the exact test timestamp.
result: pass

### 2. CRT-P8b live alert path
expected: A governed CRT bar sequence through the live Docker stack produces exactly one `CRT-P8b` alert at `crt_entry_admitted_waiting_progress`, with `provisional=true` persisted and included in the delivered Telegram message text.
result: pass

### 3. Worker retry after forced failed delivery
expected: With `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=RETRY` enabled and the live stack rebuilt, a matching CRT alert persists attempt 1 as `retry_pending`, then `POST /run-once` creates attempt 2 as `delivered` for the same alert chain.
result: pass

## Summary

total: 3
passed: 3
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

[]
