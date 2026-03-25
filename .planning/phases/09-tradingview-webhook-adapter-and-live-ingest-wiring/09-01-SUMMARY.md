---
phase: 09-tradingview-webhook-adapter-and-live-ingest-wiring
plan: "01"
subsystem: api
tags: [fastapi, pydantic, tradingview, webhook, ingestor]

requires:
  - phase: 03-ingestion-service
    provides: "POST /bars endpoint, normalize_bar_payload pipeline, persist_market_bar, forward_bar_to_engine"

provides:
  - "POST /bars/tradingview endpoint on ingestor service"
  - "TradingViewWebhookPayload Pydantic model with extra=ignore"
  - "parse_bool() helper matching legacy bridge truthy set"
  - "derive_instrument() stripping TradingView continuous contract suffix"
  - "allowed_symbol config field with MES1! default"

affects:
  - 09-tradingview-webhook-adapter-and-live-ingest-wiring

tech-stack:
  added: []
  patterns:
    - "TV payload translated to IncomingBarPayload before entering existing normalize->persist->forward pipeline"
    - "Pydantic model with extra=ignore for external webhook payloads that may contain unexpected fields"
    - "Instrument derivation via regex strip of trailing digits+! (MES1! -> MES)"

key-files:
  created: []
  modified:
    - services/ingestor/app/schemas.py
    - services/ingestor/app/config.py
    - services/ingestor/app/main.py

key-decisions:
  - "TradingViewWebhookPayload uses extra=ignore (not forbid) so TV's variable webhook fields don't cause 422 rejections"
  - "Decimal(str(payload.open)) pattern used for float->Decimal conversion to avoid IEEE float precision artifacts"
  - "POST /bars/tradingview returns 200 (not 202) to mirror legacy bridge_tradingview.py behavior"
  - "allowed_symbol defaults to MES1! matching CONTEXT.md specification (legacy used /MES)"

patterns-established:
  - "External webhook adapters: translate to internal payload type, then reuse existing pipeline — no duplication"
  - "Symbol validation: 400 HTTPException on mismatch matches legacy ValueError-to-400 behavior"

requirements-completed: [TV-ADAPT-01, TV-ADAPT-02, TV-ADAPT-03, TV-ADAPT-04]

duration: 8min
completed: 2026-03-24
---

# Phase 9 Plan 01: TradingView Webhook Adapter Summary

**POST /bars/tradingview endpoint on ingestor translating TradingView webhook JSON into IncomingBarPayload via parse_bool/derive_instrument helpers, feeding existing normalize->persist->forward pipeline**

## Performance

- **Duration:** 8 min
- **Started:** 2026-03-24T00:33:00Z
- **Completed:** 2026-03-24T00:41:00Z
- **Tasks:** 2
- **Files modified:** 3

## Accomplishments

- Added `TradingViewWebhookPayload` Pydantic model with `extra="ignore"` — TradingView's extra webhook fields are silently dropped, not rejected
- Added `allowed_symbol: str = "MES1!"` to ingestor `Settings`, replacing the legacy standalone `SYMBOL` env var
- Ported `parse_bool()` and `derive_instrument()` helpers from legacy `bridge_tradingview.py` into `main.py`, then wired `POST /bars/tradingview` to reuse the full existing normalize -> persist -> forward pipeline

## Task Commits

Each task was committed atomically:

1. **Task 1: Add TradingView schema and ALLOWED_SYMBOL config** - `1bf79c6` (feat)
2. **Task 2: Add POST /bars/tradingview endpoint with full TV-to-internal translation** - `ef2cdef` (feat)

## Files Created/Modified

- `services/ingestor/app/schemas.py` - Added `TradingViewWebhookPayload` model + `from typing import Any` import
- `services/ingestor/app/config.py` - Added `allowed_symbol: str = "MES1!"` to `Settings`
- `services/ingestor/app/main.py` - Added `parse_bool()`, `derive_instrument()`, and `POST /bars/tradingview` endpoint with complete TV-to-IncomingBarPayload translation

## Decisions Made

- `TradingViewWebhookPayload` uses `extra="ignore"` because TradingView webhooks include variable metadata fields that must not cause 422 rejections
- `Decimal(str(payload.open))` pattern for float->Decimal conversion prevents IEEE 754 floating-point precision artifacts (e.g., `Decimal(1.1)` produces 15+ digit artifact; `Decimal("1.1")` is exact)
- Endpoint returns 200 (not 202) to match legacy `bridge_tradingview.py` semantics — callers expecting synchronous acknowledgment
- `allowed_symbol` defaults to `MES1!` as specified in CONTEXT.md (legacy bridge used `/MES` via SYMBOL env var)

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

Python executable not on PATH in bash environment; found at `/c/Users/pbloc/AppData/Local/Programs/Python/Python310/python.exe`. Verification commands adjusted accordingly.

## User Setup Required

None - no external service configuration required. The `ALLOWED_SYMBOL` env var sets `settings.allowed_symbol` if the default `MES1!` needs to be overridden.

## Next Phase Readiness

- `POST /bars/tradingview` is fully wired and ready to receive live TradingView webhook POSTs
- No changes to engine, ORB, CRT, router, alerter, or worker — zero regression surface
- Phase 09-02 (if planned) can wire up live webhook delivery and end-to-end integration tests

---
*Phase: 09-tradingview-webhook-adapter-and-live-ingest-wiring*
*Completed: 2026-03-24*
