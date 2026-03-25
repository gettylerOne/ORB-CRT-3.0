# Phase 9: TradingView Webhook Adapter and Live Ingest Wiring - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Port `gsd_handoff/legacy/bridge_tradingview.py` `normalize_tv_payload()` behavior faithfully into the ingestor as a new `POST /bars/tradingview` endpoint. Resolve the one schema gap (legacy had no `instrument` field; new `IncomingBarPayload` requires it). Wire live `.env` credentials (Telegram bot token, chat ID) so the full stack delivers real alerts. No governance logic changes — this phase is adapter + credential wiring only.

</domain>

<decisions>
## Implementation Decisions

### Adapter endpoint placement
- New endpoint: `POST /bars/tradingview` on the ingestor service (not a separate bridge service)
- Accepts TradingView webhook JSON directly; normalizes to `IncomingBarPayload`; feeds the same `normalize_bar_payload()` → `persist_market_bar()` → `forward_bar_to_engine()` pipeline already in place
- Endpoint path `/tv` (legacy) is renamed to `/bars/tradingview` to match ingestor URL conventions

### TradingView payload fields accepted
Exact fields the endpoint accepts (sourced from `bridge_tradingview.py normalize_tv_payload()`):

| TV field | Required | Type | Handling |
|----------|----------|------|----------|
| `symbol` | optional | string | Validated against `ALLOWED_SYMBOL` env var; mismatch → 400 |
| `ts` | optional | string | Used if present; else falls back to `time` field; else current UTC ISO |
| `time` | optional | string | Fallback if `ts` absent |
| `open` | required | float | Converted to `Decimal` for `IncomingBarPayload` |
| `high` | required | float | Converted to `Decimal` |
| `low` | required | float | Converted to `Decimal` |
| `close` | required | float | Converted to `Decimal` |
| `vwap` | required | float | Converted to `Decimal` — must come from Pine Script plot variable in TV alert |
| `major_news` | optional | bool-like | Defaults `False`; parses truthy strings (`"true"`, `"1"`, `"yes"`, `"y"`, `"on"`) |

### Symbol-to-instrument derivation (the schema gap)
- Legacy bridge validated `symbol` but never forwarded it as `instrument` (it used a global `ALLOWED_SYMBOL` env var)
- New `IncomingBarPayload` requires `instrument: str`
- **Derivation rule:** Strip the TradingView continuous contract suffix — trailing digits followed by `!` — from the symbol string
  - `MES1!` → `MES`
  - `ES1!` → `ES`
  - `NQ1!` → `NQ`
  - Pattern: `re.sub(r'\d+!$', '', symbol.strip())` — if no `!` suffix (spot/plain symbol), use symbol as-is
- `ALLOWED_SYMBOL` env var added to ingestor `Settings` (default `MES1!`)

### Symbol validation
- Preserve legacy behavior: if `symbol` field present in payload AND `ALLOWED_SYMBOL` configured, reject mismatch with HTTP 400 and structured error
- If `symbol` absent in payload, derive instrument from `ALLOWED_SYMBOL` (same as legacy fallback)

### Live credential wiring
- `TELEGRAM_MODE=live` set in `.env` (was `stub`)
- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` moved from `gsd_handoff/legacy/.env` into project `.env`
- `.env` is gitignored — credentials never committed
- `.env.example` updated to document these fields with placeholder values

### ENV_PROFILE
- `ENV_PROFILE=live` in `.env` when deployed for live operation

### Governance invariants — unchanged
- No changes to engine, ORB evaluator, CRT evaluator, router, alerter, or worker
- `normalize_bar_payload()` called unchanged after TV→internal translation
- Dedup hash computed from normalized fields — same dedup behavior as `POST /bars`
- Session clock, ORB-first, CRT-secondary, no blending, Telegram delivery-only, no auto-execution — all untouched
- First CRT alert at `crt_entry_admitted_waiting_progress` — untouched

### Claude's Discretion
- Exact Pydantic schema name for TV payload (`TradingViewWebhookPayload` or similar)
- Whether to return forwarded normalized fields in 200 response (legacy did; can mirror or return minimal `{status: accepted, raw_bar_id}`)
- Error message text for rejected symbols or missing required fields

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Source of truth for adapter behavior
- `gsd_handoff/legacy/bridge_tradingview.py` — Canonical implementation to port: `normalize_tv_payload()`, `parse_bool()`, symbol validation, ts/time fallback logic
- `gsd_handoff/legacy/.env` — Live credentials (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) and `ALLOWED_SYMBOL=MES1!` configuration values

### Ingestor integration points
- `services/ingestor/app/main.py` — Add `POST /bars/tradingview` endpoint here; reuse existing pipeline calls
- `services/ingestor/app/schemas.py` — Add `TradingViewWebhookPayload` Pydantic schema
- `services/ingestor/app/config.py` — Add `allowed_symbol: str` field to `Settings`
- `services/ingestor/app/normalization.py` — `normalize_bar_payload()` remains unchanged; TV adapter translates TO `IncomingBarPayload` before calling it

### Credential wiring targets
- `.env` — Needs `TELEGRAM_MODE=live`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `ENV_PROFILE=live`
- `.env.example` — Document new fields with placeholder values (no real tokens)

### Governance invariants (must not drift)
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — 24 hard constraints; none may change in this phase
- `services/engine/app/main.py` — Engine receives same `ForwardBarPayload` it always has; no changes here

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `services/ingestor/app/main.py` `POST /bars` handler — exact pipeline to reuse: `normalize_bar_payload()` → `persist_market_bar()` → `forward_bar_to_engine()`. TV endpoint calls same three functions after translating payload.
- `services/ingestor/app/normalization.py` `normalize_bar_payload(IncomingBarPayload)` — untouched; TV adapter produces `IncomingBarPayload` and hands off here
- `services/ingestor/app/schemas.py` `IncomingBarPayload` — target schema; TV adapter must produce this exactly
- `services/ingestor/app/config.py` `Settings` — add `allowed_symbol: str = "MES1!"` here

### Established Patterns
- All ingestor schemas use `ConfigDict(extra="forbid")` — `TradingViewWebhookPayload` should use `extra="ignore"` to tolerate extra TV webhook fields silently (TradingView can send extra fields)
- Ingestor returns `{"status": "duplicate", "raw_bar_id": ..., "detail": ...}` on 409 — dedup is handled by `persist_market_bar()`; TV endpoint gets this for free by reusing the pipeline
- Pydantic `Decimal` used for all price fields in `IncomingBarPayload` — TV floats coerced to `Decimal` via `str()` wrapping or direct coercion

### Integration Points
- TV adapter translates payload → calls identical pipeline as `POST /bars` → engine receives unchanged `ForwardBarPayload`
- `TELEGRAM_MODE=live` is purely an alerter config change — no ingestor or engine changes needed for live delivery

</code_context>

<specifics>
## Specific Ideas

- Preserve `parse_bool()` behavior exactly from legacy: `True` for `"1"`, `"true"`, `"yes"`, `"y"`, `"on"` (case-insensitive); everything else `False`
- Legacy used `ThreadingHTTPServer` on port 9000; new system has no separate bridge process — ingestor IS the receiver; port 9000 is no longer needed
- TradingView alert template must include `vwap` as a Pine Script plot value (it's not a built-in TV variable) — this is operator-managed, not a code concern, but the plan should note it in setup instructions
- `BOT_BAR_URL` in legacy was `http://127.0.0.1:8100/bar` pointing at `live_runner.py POST /bar` — the equivalent in the new system is the ingestor `POST /bars/tradingview` itself (ingestor replaced both bridge and runner's intake)

</specifics>

<deferred>
## Deferred Ideas

- ngrok/public URL setup for TradingView webhook delivery — operational concern, not a code task; operator configures ngrok pointing at ingestor port 8001
- Databento live feed integration (`gsd_handoff/legacy/databento_fetcher.py`) — separate ingestion path, own phase if needed
- `/bars/tradingview` authentication (shared secret header) — security hardening, separate phase

</deferred>

---

*Phase: 09-tradingview-webhook-adapter-and-live-ingest-wiring*
*Context gathered: 2026-03-24*
