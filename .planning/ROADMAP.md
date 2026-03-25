# Roadmap: ORB-CRT Live Alert Bot 3.0

## Overview

A governed behavioral rebuild of a live trading alert system, ported from a single-file runtime into a containerized, PostgreSQL-backed, service-separated architecture. The build sequence follows strict dependency order: infrastructure must be correct before data, data before logic, session before ORB, ORB before CRT, routing before delivery, and delivery before shadow-run. Every phase delivers a verifiable capability and gates the next. The milestone target is shadow-run-ready — cutover only after acceptance tests A–F pass and shadow parity is confirmed at zero critical divergences.

## Phases

**Phase Numbering:**
- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Infrastructure Scaffold** - Docker Compose stack, service skeletons, healthchecks, timezone, env separation (completed 2026-03-24)
- [x] **Phase 2: Data Layer** - Complete PostgreSQL schema and Alembic migrations from day one (completed 2026-03-24)
- [x] **Phase 3: Ingestion Service** - TradingView webhook intake, bar validation, normalization, persistence (completed 2026-03-24)
- [x] **Phase 4: Session Engine** - Chicago session clock ported, session governance wired, audit trail foundation (completed 2026-03-24)
- [x] **Phase 5: ORB Engine** - ORB strategy ported from orb_bot.py, all phases correct, persisted (completed 2026-03-24)
- [x] **Phase 6: CRT Engine + Router** - CRT ported, first-alert invariant guarded, parallel routing wired, persisted (completed 2026-03-24)
- [x] **Phase 7: Alerter + Worker + Delivery Lifecycle** - Telegram delivery, idempotent dedup, retry, worker, full alert lifecycle (completed 2026-03-24)
- [x] **Phase 8: Shadow-Run + Acceptance Gate** - Shadow stack, per-bar comparator, parity verdict, A-F acceptance suite (completed 2026-03-24)
- [x] **Phase 9: TradingView Webhook Adapter + Live Ingest Wiring** - Port bridge_tradingview.py adapter, wire live credentials, prove adapter behavior (completed 2026-03-25)

## Phase Details

### Phase 1: Infrastructure Scaffold
**Goal**: The containerized runtime exists with correct startup ordering, timezone, environment separation, and health endpoints — every service is reachable and properly gated
**Depends on**: Nothing (first phase)
**Requirements**: INFRA-01, INFRA-03, INFRA-04, INFRA-05
**Success Criteria** (what must be TRUE):
  1. `docker-compose up` starts all 5 services (postgres, ingestor, engine, alerter, worker) with no startup race — postgres reports healthy before any app service starts
  2. All app services expose `/health` (liveness) and `/ready` (readiness with DB check) endpoints returning 200
  3. A service started without a valid `.env` file fails at startup with a validation error, not a silent runtime failure
  4. `date` output from inside any container shows `America/Chicago` time — timezone is demonstrably correct
  5. The Alembic init container wiring is in place and runs `alembic upgrade head` before any app service starts (schema content delivered in Phase 2)
**Plans:** 1/2 plans executed
Plans:
- [ ] 01-01-PLAN.md — Docker Compose stack, all service skeletons, config validation, health endpoints, timezone wiring
- [ ] 01-02-PLAN.md — Test suite (unit + smoke) and human verification of running stack

### Phase 2: Data Layer
**Goal**: The complete PostgreSQL schema exists as versioned Alembic migrations — all tables, constraints, and indexes present from the first migration, not retrofitted
**Depends on**: Phase 1
**Requirements**: INFRA-02
**Success Criteria** (what must be TRUE):
  1. `alembic upgrade head` on a fresh database creates all tables: `market_bars`, `session_snapshots`, `strategy_decisions`, `routing_outcomes`, `alert_events`, `alert_delivery_attempts`
  2. `alert_events` has a DB UNIQUE constraint on `(setup_id, alert_type, strategy)` — dedup is structural, not application-side
  3. All timestamp columns are `TIMESTAMPTZ`, not `TIMESTAMP` — timezone correctness is enforced at the schema level
  4. `alembic downgrade` to base runs without error — migrations are reversible
**Plans**: TBD

### Phase 3: Ingestion Service
**Goal**: The system accepts live bar data from TradingView, validates and normalizes it, and persists it — malformed payloads are rejected before reaching the engine
**Depends on**: Phase 2
**Requirements**: INGEST-01, INGEST-02, INGEST-03, INGEST-04, INGEST-05
**Success Criteria** (what must be TRUE):
  1. A valid bar POST to the ingestor returns 200, appears in `market_bars`, and is forwarded to the engine
  2. A bar missing required fields (ts, open, high, low, close, vwap, major_news) returns 422 with a structured error — it does not reach the database
  3. A duplicate bar (same content hash) is rejected with a logged duplicate rejection — it does not create a second `market_bars` row
  4. The engine receives the normalized bar payload with the `raw_bar_id` from `market_bars` included for audit linkage
**Plans**: TBD

### Phase 4: Session Engine
**Goal**: The Chicago session clock is correctly ported and governs all subsequent evaluation — every bar produces a correct session snapshot, and off-hours suppression is audited
**Depends on**: Phase 3
**Requirements**: SESSION-01, SESSION-02, SESSION-03, SESSION-04, SESSION-05, AUDIT-01, AUDIT-02
**Success Criteria** (what must be TRUE):
  1. A bar timestamped 08:30-08:44 CT produces a `session_snapshot` with OR window = true, trade window = false
  2. A bar timestamped 08:45-10:29 CT produces a `session_snapshot` with OR window = false, trade window = true
  3. A bar timestamped outside 08:30-10:30 CT produces a `session_snapshot` with both windows false and a suppression record in the audit log
  4. Every processed bar has exactly one `session_snapshot` row — no bar produces zero or multiple snapshots
  5. Acceptance tests A1-A3 pass
**Plans**: TBD

### Phase 5: ORB Engine
**Goal**: The ORB strategy is correctly ported from orb_bot.py and produces all expected phases with correct logic — no behavioral change from the proven runtime
**Depends on**: Phase 4
**Requirements**: ORB-01, ORB-02, ORB-03, ORB-04, ORB-05, ORB-06
**Success Criteria** (what must be TRUE):
  1. A bar sequence spanning the OR window produces `building_or` phase outputs with the correct high/low accumulation
  2. An OR range outside configured width bounds produces `or_width_invalid` disqualification — not a breakout attempt
  3. All 10 ORB phases (`outside_trade_window`, `building_or`, `or_not_ready`, `or_width_invalid`, `watch_long_retest`, `watch_short_retest`, `no_breakout`, `retest_timeout`, `long_conditions_met_but_not_fired`, `short_conditions_met_but_not_fired`) are observable in `strategy_decisions` rows across a full session replay
  4. Every ORB evaluation persists to `strategy_decisions` with strategy name, phase, fired flag, decision payload, and correct foreign keys to `session_snapshot` and `market_bar`
  5. Acceptance tests B1-B2 pass
**Plans**: 3 plans
Plans:
- [ ] 05-01-PLAN.md - stage the legacy ORB source and define the ORB-only contract before implementation
- [ ] 05-02-PLAN.md - port the pure ORB evaluator with unit proofs for governed phase transitions
- [ ] 05-03-PLAN.md - persist ORB decisions in the engine path and prove B1/B2 behavior in the running stack

### Phase 6: CRT Engine + Router
**Goal**: CRT is correctly ported and the router wires ORB-primary/CRT-secondary parallel evaluation with correct gating — the first-alert timing invariant is explicitly guarded and the off-hours CRT activation bug cannot recur
**Depends on**: Phase 5
**Requirements**: CRT-01, CRT-02, CRT-03, CRT-04, CRT-05, CRT-06, ROUTE-01, ROUTE-02, ROUTE-03, ROUTE-04, ROUTE-05, ROUTE-06, AUDIT-03
**Success Criteria** (what must be TRUE):
  1. A bar that triggers CRT entry produces a surfaced alert only at `crt_entry_admitted_waiting_progress` — not at any target, progress, or retrospective state
  2. A bar outside `eligible_trade_window` produces zero CRT evaluation and a logged CRT-blocked suppression record — the off-hours CRT activation path is closed
  3. A bar during OR window (08:30-08:44 CT) produces ORB evaluation and zero CRT evaluation
  4. When both ORB and CRT fire on the same bar, ORB surfaces first and CRT second in the `routing_outcomes` record
  5. Every `routing_outcomes` row has correct foreign keys linking back through `strategy_decisions` to `session_snapshot` to `market_bar`
  6. Acceptance tests B3, C1-C5 pass
**Plans**: TBD

### Phase 7: Alerter + Worker + Delivery Lifecycle
**Goal**: Surfaced alerts are delivered to Telegram with idempotent dedup, exponential-backoff retry, and a complete persisted delivery lifecycle — no duplicate sends across restarts, no lost alerts, CRT always labeled provisional
**Depends on**: Phase 6
**Requirements**: ALERT-01, ALERT-02, ALERT-03, ALERT-04, ALERT-05, ALERT-06, AUDIT-04, AUDIT-05
**Success Criteria** (what must be TRUE):
  1. A surfaced alert produces a Telegram message containing strategy name, instrument, session_day, direction, entry, stop, target, alert_id, and timestamp
  2. A CRT alert Telegram message contains a provisional label — it is visually distinguishable from an ORB alert
  3. Sending the same surfaced alert twice (simulated restart) delivers one Telegram message, not two — DB UNIQUE constraint blocks the second insert
  4. A Telegram API timeout results in a retry with exponential backoff; after max retries the `alert_events` row is marked `failed`, not left pending
  5. The worker service detects `failed` delivery attempts and retries them within the configurable retry window
  6. Acceptance tests D1-D3, E1 pass
**Plans**: TBD

### Phase 8: Shadow-Run + Acceptance Gate
**Goal**: The new system runs beside the legacy bot on identical bar inputs, produces a per-bar routing comparison, and the parity verdict is PASS at zero critical divergences — cutover is unblocked
**Depends on**: Phase 7
**Requirements**: SHADOW-01, SHADOW-02, SHADOW-03, SHADOW-04
**Success Criteria** (what must be TRUE):
  1. `docker-compose -f docker-compose.yml -f docker-compose.shadow.yml up` starts a shadow engine and alerter-shadow alongside the production stack — shadow alerter does not send Telegram messages
  2. Each processed bar produces a shadow comparison record showing MATCH or DIVERGE for routing outcome and suppression reason — alert count alone is not the comparison metric
  3. The full A-F acceptance test suite runs as automated pytest tests and all tests pass
  4. The parity verdict script outputs PASS when zero critical divergences are present across a representative session replay
**Plans:** 3/3 plans complete
Plans:
- [x] 08-01-PLAN.md — Shadow infrastructure: docker-compose.shadow.yml, ShadowComparison model + migration, comparator module, replay script
- [x] 08-02-PLAN.md — A-E acceptance test suite (A1-A3, B1-B3, C1-C5, D1-D3, E1-E3)
- [x] 08-03-PLAN.md — F1-F5 parity tests, parity verdict CLI, full suite verification

### Phase 9: TradingView Webhook Adapter + Live Ingest Wiring
**Goal**: The legacy TradingView bridge is ported into the ingestor as `POST /bars/tradingview`, faithfully replicating `normalize_tv_payload()` behavior including symbol validation, instrument derivation, and timestamp fallback — live credentials are wired and adapter behavior is unit-proven
**Depends on**: Phase 8
**Requirements**: TV-ADAPT-01, TV-ADAPT-02, TV-ADAPT-03, TV-ADAPT-04, TV-ADAPT-05, TV-ADAPT-06
**Success Criteria** (what must be TRUE):
  1. `POST /bars/tradingview` with a valid TradingView webhook JSON returns 200 with `raw_bar_id` and flows through the existing normalize -> persist -> forward pipeline
  2. Symbol mismatch against `ALLOWED_SYMBOL` returns 400 with structured error — preserving legacy bridge behavior
  3. Instrument derived by stripping continuous contract suffix (MES1! -> MES) — the schema gap between legacy bridge and new `IncomingBarPayload.instrument` is closed
  4. Timestamp fallback chain (ts -> time -> current UTC) and `parse_bool()` truthy set match legacy exactly
  5. Unit tests prove all adapter behaviors: parse_bool, derive_instrument, symbol validation, ts/time fallback, extra field tolerance, duplicate handling
  6. `.env.example` documents `ALLOWED_SYMBOL` and live credential usage — no real secrets committed
**Plans:** 2/2 plans complete
Plans:
- [ ] 09-01-PLAN.md — TradingView schema, config, and POST /bars/tradingview endpoint with full TV-to-internal translation
- [ ] 09-02-PLAN.md — Unit tests proving adapter behavior + .env.example credential documentation

## Progress

**Execution Order:**
Phases execute in numeric order: 1 -> 2 -> 3 -> 4 -> 5 -> 6 -> 7 -> 8 -> 9 -> 10

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Infrastructure Scaffold | 2/2 | Complete | 2026-03-24 |
| 2. Data Layer | 1/1 | Complete | 2026-03-24 |
| 3. Ingestion Service | 2/2 | Complete | 2026-03-24 |
| 4. Session Engine | 2/2 | Complete | 2026-03-24 |
| 5. ORB Engine | 3/3 | Complete | 2026-03-24 |
| 6. CRT Engine + Router | 4/4 | Complete | 2026-03-24 |
| 7. Alerter + Worker + Delivery Lifecycle | 4/4 | Complete | 2026-03-24 |
| 8. Shadow-Run + Acceptance Gate | 3/3 | Complete | 2026-03-24 |
| 9. TradingView Adapter + Live Wiring | 2/2 | Complete   | 2026-03-25 |
| 10. Live-Proof Operational Gaps | 0/2 | Planned | - |

### Phase 10: Live-proof operational gaps: duplicate resend rejection, CRT-P8b alert path, and worker retry on forced failure

**Goal:** Three operational gaps are proven under live-stack conditions: (1) duplicate TradingView webhook resend is rejected with 409, (2) CRT-P8b alert fires at crt_entry_admitted_waiting_progress with provisional label, (3) worker retry picks up forced-failed delivery and retries successfully
**Requirements**: LIVEPROOF-01, LIVEPROOF-02, LIVEPROOF-03
**Depends on:** Phase 9
**Success Criteria** (what must be TRUE):
  1. Sending the same TradingView webhook payload twice returns 200 then 409, with exactly one market_bars row
  2. A CRT bar sequence produces a CRT-P8b alert at crt_entry_admitted_waiting_progress with provisional=true, delivered with provisional label in Telegram message
  3. A forced-failed delivery (RETRY instrument) produces retry_pending, and after worker /run-once the attempt is retried to delivered status
**Plans:** 2 plans

Plans:
- [ ] 10-01-PLAN.md — Duplicate TV resend rejection proof + worker retry after forced failure proof
- [ ] 10-02-PLAN.md — CRT-P8b live alert path proof
