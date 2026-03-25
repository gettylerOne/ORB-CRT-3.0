# Requirements: ORB-CRT Live Alert Bot 3.0

**Defined:** 2026-03-24
**Core Value:** Governed strategy evaluation with zero behavioral drift: the right alert fires at the right moment with a complete reconstructable audit trail, and the wrong alerts are provably suppressed.

## v1 Requirements

### Infrastructure

- [x] **INFRA-01**: System runs as 5-service Docker Compose stack (ingestor, engine, alerter, worker, postgres) with healthchecks and `depends_on: condition: service_healthy` ordering
- [ ] **INFRA-02**: PostgreSQL database with Alembic migrations run as an init-container — full schema from day one, no startup-embedded migrations
- [x] **INFRA-03**: All configuration loaded from `.env` files with no hardcoded secrets; pydantic-settings validation at startup; explicit env separation (dev / test / shadow / live)
- [x] **INFRA-04**: Liveness and readiness health endpoints on all services (`/health` liveness, `/ready` readiness with DB check)
- [x] **INFRA-05**: Dockerfile includes `tzdata` package; `TZ=America/Chicago` set via Docker Compose environment — timezone must be correct or all session logic fails silently

### Ingestion

- [ ] **INGEST-01**: Ingestor service accepts POST bar payloads from TradingView webhook bridge
- [ ] **INGEST-02**: Ingestor validates payload shape — rejects bars missing required fields (ts, open, high, low, close, vwap, major_news) with structured error response
- [ ] **INGEST-03**: Ingestor normalizes accepted bars to canonical contract and persists to `market_bars` table
- [ ] **INGEST-04**: Ingestor detects and rejects duplicate bars via content-hash (port from orb_bot.py `_bar_key` logic); duplicate rejections logged
- [ ] **INGEST-05**: Ingestor forwards normalized bars to engine service via internal HTTP; raw bar id included in forward payload for audit linkage

### Session Governance

- [ ] **SESSION-01**: Session clock operates in `America/Chicago` (ZoneInfo); day reset occurs on new session-day boundary
- [ ] **SESSION-02**: OR window (08:30–08:45 CT) correctly identified; ORB enters building state; CRT remains blocked
- [ ] **SESSION-03**: Eligible trade window (08:45–10:30 CT) correctly identified; both strategies eligible for evaluation
- [ ] **SESSION-04**: Post-session (after 10:30 CT) and pre-session (before 08:30 CT) correctly identified; no alerts may surface
- [ ] **SESSION-05**: Session snapshot persisted to `session_snapshots` table for every processed bar

### ORB Engine

- [ ] **ORB-01**: ORB engine ported from `orb_bot.py` `OrbEngine.on_bar()` into engine service — no behavioral change from proven runtime
- [ ] **ORB-02**: OR building state preserved: `building_or` phase produced during 08:30–08:45 CT; OR high/low accumulated correctly
- [ ] **ORB-03**: OR width validation preserved: `or_width_invalid` disqualification phase produced when width outside configured bounds
- [ ] **ORB-04**: All ORB phases produced correctly: `outside_trade_window`, `building_or`, `or_not_ready`, `or_width_invalid`, `watch_long_retest`, `watch_short_retest`, `no_breakout`, `retest_timeout`, `long_conditions_met_but_not_fired`, `short_conditions_met_but_not_fired`
- [ ] **ORB-05**: ORB config parameters preserved: OR_MIN_POINTS, OR_MAX_POINTS, RETEST_TOLERANCE_POINTS, MAX_BREAKOUT_CANDLE_POINTS, MIN_RR, RETEST_MAX_BARS, MIN_ACTIONABLE_GRADE, MAX_ALERTS_PER_DAY
- [ ] **ORB-06**: ORB decision persisted to `strategy_decisions` table with strategy name, phase, fired, decision payload, session_snapshot_id, market_bar_id

### CRT Engine

- [ ] **CRT-01**: CRT engine ported from `crt_live_detector.py` `CRTLiveDetector.on_bar()` into engine service — no behavioral change from proven runtime
- [ ] **CRT-02**: CRT first alert fires at `crt_entry_admitted_waiting_progress` only — not from target_reached, progress checkpoint, or any other retrospective state
- [ ] **CRT-03**: CRT intermediate states (`no_pending_setup`, `waiting_after_setup`, `crt_trigger_not_ready`, `crt_close_location_failed`) produce no surfaced alert
- [ ] **CRT-04**: CRT later states (`crt_target_reached_after_alert`, `crt_progress_checkpoint_reached_after_alert`, `crt_progress_checkpoint_failed`) are audit-only — no second initial alert generated
- [ ] **CRT-05**: No duplicate first-alert for the same CRT setup across multiple bar calls (alert_id dedup preserved)
- [ ] **CRT-06**: CRT decision persisted to `strategy_decisions` table with same contract as ORB

### Routing

- [ ] **ROUTE-01**: ORB always evaluated first on every closed bar
- [ ] **ROUTE-02**: Both ORB and CRT evaluated independently during `eligible_trade_window` (parallel model — operator confirmed)
- [ ] **ROUTE-03**: CRT blocked (not eligible) outside `eligible_trade_window`
- [ ] **ROUTE-04**: CRT blocked (not eligible) during OR window (08:30–08:45 CT)
- [ ] **ROUTE-05**: ORB-first / CRT-secondary precedence maintained when both fire on same bar (ORB surfaced first, CRT second)
- [ ] **ROUTE-06**: Routing outcome persisted to `routing_outcomes` table: orb_phase, orb_eligible, crt_eligible, crt_phase, route_phase, surfaced_count, surfaced_strategies

### Audit Trail

- [ ] **AUDIT-01**: Every processed bar produces a reconstructable audit record: market_bar -> session_snapshot -> ORB decision -> CRT decision -> routing_outcome
- [ ] **AUDIT-02**: Suppression paths persisted — when no alert surfaces, the reason (off-hours, OR building, trigger not ready, etc.) is logged as a first-class record
- [ ] **AUDIT-03**: Alert events table stores every surfaced alert: alert_id, strategy, instrument, session_day, direction, entry, stop, target, provisional flag, dedupe_key, qualification_basis, surfaced_at
- [ ] **AUDIT-04**: Alert delivery attempts table stores each delivery attempt: attempt_number, channel, delivery_status, provider_response, attempted_at
- [ ] **AUDIT-05**: All foreign key linkages maintained: delivery_attempt -> alert_event -> routing_outcome -> strategy_decision -> session_snapshot -> market_bar

### Alerting

- [ ] **ALERT-01**: Alerter service receives surfaced alerts from engine via internal HTTP; formats Telegram message; delivers via Telegram Bot API
- [ ] **ALERT-02**: Dedupe_key derived from stable combination (strategy + session_day + instrument + direction + alert_id); DB UNIQUE constraint prevents duplicate delivery across restarts
- [ ] **ALERT-03**: Telegram send retried with exponential backoff (tenacity) for transient failures; permanent failures marked as failed, not retried indefinitely
- [ ] **ALERT-04**: Worker service polls `alert_delivery_attempts` for failed/pending records and retries within configurable window
- [ ] **ALERT-05**: CRT alerts labeled provisional in every Telegram message — CRT-P8b must not appear certified-equivalent to ORB
- [ ] **ALERT-06**: Every surfaced alert payload includes: strategy name, instrument, session_day, direction, entry, stop, target, alert_id, timestamp

### Shadow-Run and Validation

- [x] **SHADOW-01**: Shadow-run mode runs new engine service alongside legacy bot on the same bar inputs — driven by `docker-compose.shadow.yml` override
- [x] **SHADOW-02**: Per-bar comparison of routing outcomes and suppression reasons (not just alert counts) — logged to shadow comparison table or structured log
- [x] **SHADOW-03**: Acceptance test suite covers all A-F test cases from `ACCEPTANCE_TEST_CASES.md` as runnable tests (pytest or equivalent)
- [x] **SHADOW-04**: Automated cutover parity gate: zero critical divergences in routing outcomes required before cutover is allowed

### TradingView Adapter and Live Wiring

- [x] **TV-ADAPT-01**: `POST /bars/tradingview` endpoint on ingestor accepts TradingView webhook JSON and translates to `IncomingBarPayload` — faithful port of `bridge_tradingview.py normalize_tv_payload()`
- [x] **TV-ADAPT-02**: Symbol validation preserves legacy behavior: if `symbol` field present and `ALLOWED_SYMBOL` configured, mismatch returns HTTP 400 with structured error
- [x] **TV-ADAPT-03**: Instrument derived by stripping TradingView continuous contract suffix (`\d+!$`) from symbol string (MES1! -> MES, ES1! -> ES)
- [x] **TV-ADAPT-04**: Timestamp fallback chain matches legacy: `ts` field -> `time` field -> current UTC ISO; `major_news` parsed with `parse_bool` matching legacy truthy set (`1`, `true`, `yes`, `y`, `on`)
- [x] **TV-ADAPT-05**: Unit tests prove adapter behavior: parse_bool truthy/falsy, derive_instrument, symbol validation, ts/time fallback, extra field tolerance, pipeline reuse
- [x] **TV-ADAPT-06**: `.env.example` documents `ALLOWED_SYMBOL`, `TELEGRAM_MODE=live` usage, and all credential placeholders — no real secrets committed

---

## v2 Requirements

### Observability Enhancements

- **OBS-01**: Telegram chart delivery (orb_bot.py QuickChart integration) for ORB alerts
- **OBS-02**: Morning-test snapshot endpoint (`/morning-test` health pre-check)
- **OBS-03**: No-trade alert delivery to Telegram (operator opt-in)
- **OBS-04**: Prometheus metrics exposure or structured metrics endpoint

### Operational Tooling

- **OPS-01**: Admin endpoint to inspect current ORB/CRT state without live bar injection
- **OPS-02**: Replay endpoint: reprocess historical bars from `market_bars` table against current engine

---

## Out of Scope

| Feature | Reason |
|---------|--------|
| Trade execution / order placement | Governed non-goal — alert-only system, no broker integration |
| FVG in active live routing | FVG is reserve research baseline only — excluded from active alert flow |
| Strategy redesign | Controlled behavioral rebuild only — strategy rules must not change |
| ORB/CRT blending or hybrid logic | Strategies must remain governed-separate |
| Stricter ORB-disqualification CRT gate | Operator confirmed: use parallel evaluation model (both during eligible_trade_window) |
| Telegram as decision engine | Delivery layer only — no strategy logic in alerter |
| Auto-promote CRT to certified status | CRT-P8b remains provisional in all surfacing and delivery |
| Broker/exchange connectivity | No order routing, position management, or execution monitoring |

---

## Traceability

*Updated 2026-03-24 after roadmap creation — phase numbers reflect final 8-phase roadmap.*

| Requirement | Phase | Status |
|-------------|-------|--------|
| INFRA-01 | Phase 1 | Complete |
| INFRA-02 | Phase 2 | Pending |
| INFRA-03 | Phase 1 | Complete |
| INFRA-04 | Phase 1 | Complete |
| INFRA-05 | Phase 1 | Complete |
| INGEST-01 | Phase 3 | Pending |
| INGEST-02 | Phase 3 | Pending |
| INGEST-03 | Phase 3 | Pending |
| INGEST-04 | Phase 3 | Pending |
| INGEST-05 | Phase 3 | Pending |
| SESSION-01 | Phase 4 | Pending |
| SESSION-02 | Phase 4 | Pending |
| SESSION-03 | Phase 4 | Pending |
| SESSION-04 | Phase 4 | Pending |
| SESSION-05 | Phase 4 | Pending |
| ORB-01 | Phase 5 | Pending |
| ORB-02 | Phase 5 | Pending |
| ORB-03 | Phase 5 | Pending |
| ORB-04 | Phase 5 | Pending |
| ORB-05 | Phase 5 | Pending |
| ORB-06 | Phase 5 | Pending |
| CRT-01 | Phase 6 | Pending |
| CRT-02 | Phase 6 | Pending |
| CRT-03 | Phase 6 | Pending |
| CRT-04 | Phase 6 | Pending |
| CRT-05 | Phase 6 | Pending |
| CRT-06 | Phase 6 | Pending |
| ROUTE-01 | Phase 6 | Pending |
| ROUTE-02 | Phase 6 | Pending |
| ROUTE-03 | Phase 6 | Pending |
| ROUTE-04 | Phase 6 | Pending |
| ROUTE-05 | Phase 6 | Pending |
| ROUTE-06 | Phase 6 | Pending |
| AUDIT-01 | Phase 4 | Pending |
| AUDIT-02 | Phase 4 | Pending |
| AUDIT-03 | Phase 6 | Pending |
| AUDIT-04 | Phase 7 | Pending |
| AUDIT-05 | Phase 7 | Pending |
| ALERT-01 | Phase 7 | Pending |
| ALERT-02 | Phase 7 | Pending |
| ALERT-03 | Phase 7 | Pending |
| ALERT-04 | Phase 7 | Pending |
| ALERT-05 | Phase 7 | Pending |
| ALERT-06 | Phase 7 | Pending |
| SHADOW-01 | Phase 8 | Complete |
| SHADOW-02 | Phase 8 | Complete |
| SHADOW-03 | Phase 8 | Complete |
| SHADOW-04 | Phase 8 | Complete |
| TV-ADAPT-01 | Phase 9 | Complete |
| TV-ADAPT-02 | Phase 9 | Complete |
| TV-ADAPT-03 | Phase 9 | Complete |
| TV-ADAPT-04 | Phase 9 | Complete |
| TV-ADAPT-05 | Phase 9 | Complete |
| TV-ADAPT-06 | Phase 9 | Complete |

**Coverage:**
- v1 requirements: 50 total
- Mapped to phases: 50
- Unmapped: 0

**Phase distribution:**
- Phase 1 (Infrastructure Scaffold): INFRA-01, INFRA-03, INFRA-04, INFRA-05 -- 4 requirements
- Phase 2 (Data Layer): INFRA-02 -- 1 requirement (schema content is the deliverable)
- Phase 3 (Ingestion Service): INGEST-01 through INGEST-05 -- 5 requirements
- Phase 4 (Session Engine): SESSION-01 through SESSION-05, AUDIT-01, AUDIT-02 -- 7 requirements
- Phase 5 (ORB Engine): ORB-01 through ORB-06 -- 6 requirements
- Phase 6 (CRT Engine + Router): CRT-01 through CRT-06, ROUTE-01 through ROUTE-06, AUDIT-03 -- 13 requirements
- Phase 7 (Alerter + Worker): ALERT-01 through ALERT-06, AUDIT-04, AUDIT-05 -- 8 requirements
- Phase 8 (Shadow-Run + Acceptance Gate): SHADOW-01 through SHADOW-04 -- 4 requirements
- Phase 9 (TradingView Adapter + Live Wiring): TV-ADAPT-01 through TV-ADAPT-06 -- 6 requirements

---
*Requirements defined: 2026-03-24*
*Last updated: 2026-03-24 after Phase 9 planning*
