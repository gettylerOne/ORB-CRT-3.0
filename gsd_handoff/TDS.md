# Technical Design Specification (TDS)
## Project: Governed Live Alert Bot Rebuild
## Runtime Target: Docker + PostgreSQL + Python + GSD workflow

## 1. Technical Objective

Build a containerized, auditable, Postgres-backed live alert platform that preserves the current validated ORB/CRT behavior while replacing the legacy monolithic runtime with a cleaner service-based architecture.

This is a controlled behavioral rewrite, not a strategy redesign.

---

## 2. Technical Principles

1. preserve governed behavior before adding convenience
2. keep strategy logic separate from delivery logic
3. persist enough information to reconstruct every decision
4. process closed bars only
5. make alerting idempotent
6. treat Telegram as delivery only
7. support shadow-run comparison before cutover

---

## 3. Target Stack

### 3.1 Language
- Python

### 3.2 Runtime / Packaging
- Docker
- Docker Compose

### 3.3 Database
- PostgreSQL

### 3.4 Configuration
- `.env`-based configuration
- no hardcoded secrets
- explicit environment separation for dev/test/shadow/live

### 3.5 Migrations
- database migrations included from day one

---

## 4. Proposed Service Architecture

## 4.1 Ingestor Service
Responsibilities:
- receive TradingView/bridge webhook traffic
- validate request payload shape
- normalize incoming market bars
- persist raw ingestion events
- hand off normalized bars for evaluation

Non-responsibilities:
- no strategy decisions
- no Telegram delivery

## 4.2 Engine Service
Responsibilities:
- session clock handling
- ORB evaluation
- CRT evaluation
- routing / strategy precedence
- alert surfacing decisions
- decision persistence

Non-responsibilities:
- no Telegram network delivery
- no trade execution

## 4.3 Alerter Service
Responsibilities:
- accept already-surfaced alerts
- format Telegram messages
- send Telegram alerts
- retry failed sends
- persist delivery lifecycle state
- prevent duplicate sends

Non-responsibilities:
- no strategy validity decisions

## 4.4 Worker Service
Responsibilities:
- asynchronous retry handling
- optional scheduled housekeeping
- optional dead-letter reprocessing
- optional reconciliation jobs

## 4.5 Postgres Service
Responsibilities:
- persistent storage
- audit history
- alert lifecycle state
- configuration snapshots if needed

---

## 5. Data Contracts

## 5.1 Market Data Contract
Every normalized bar must include:
- `ts`
- `open`
- `high`
- `low`
- `close`
- `vwap`
- `major_news`

Optional transport metadata may also be stored, but these fields are the minimum strategy contract.

## 5.2 Session Contract
The session layer must provide:
- `local_ts`
- `session_day`
- `in_or_window`
- `eligible_trade_window`
- `bar_closed`

The session clock must operate in `America/Chicago`.

## 5.3 Strategy Decision Contract
Every strategy review event must preserve:
- strategy name
- phase/state
- fired or not fired
- decision payload
- session snapshot
- timestamp
- instrument/session-day context

## 5.4 Alert Contract
Every surfaced alert must preserve:
- strategy
- alert_id
- timestamp
- instrument
- direction
- entry
- stop
- target
- provisional flag if CRT
- qualification basis
- precedence / route context

## 5.5 Audit Contract
The system must persist enough data to reconstruct:
- what bar was processed
- what the session state was
- what ORB decided
- what CRT decided
- what the router decided
- what alert was surfaced or suppressed
- what delivery attempts occurred

---

## 6. Routing Model

## 6.1 Strategy precedence
- ORB always evaluated first
- CRT only evaluated when ORB is not usable under ORB’s own governed rules

## 6.2 Off-hours protection
Off-hours or generic ORB inactivity must not open CRT.
Examples:
- `outside_trade_window`
- pre-session
- post-session
- inactive/non-actionable ORB states

## 6.3 OR-building protection
During OR construction:
- ORB remains building
- CRT remains blocked

## 6.4 CRT eligibility gate
CRT may only activate inside the governed same-day context after an explicit ORB disqualification state.

---

## 7. Strategy Engine Constraints

## 7.1 ORB engine constraints
- closed bars only
- Chicago session logic
- OR build state preserved
- ORB disqualification state preserved
- no influence from CRT logic

## 7.2 CRT engine constraints
- closed bars only
- evaluated only after router eligibility
- first alert must fire at `crt_entry_admitted_waiting_progress`
- later progress/target states are audit-only for first-alert purposes
- no influence from ORB entry logic

---

## 8. Alert Lifecycle Design

Each alert should have an explicit lifecycle state, for example:

- `created`
- `surfaced`
- `delivery_pending`
- `delivery_attempted`
- `delivered`
- `failed`
- `suppressed`
- `deduped`

This lifecycle must be persisted.

The system must support distinguishing:
- strategy decision exists
- alert was surfaced
- delivery was attempted
- delivery succeeded or failed

---

## 9. Idempotency and Dedupe

The system must define how duplicate alerts are prevented.

A dedupe key should be derived from a stable combination such as:
- strategy
- session_day
- instrument
- direction
- setup identity / entry identity
- alert phase / initial-alert type

Goal:
- one initial alert per actionable setup
- no duplicate Telegram spam
- later audit states do not re-send the initial alert unless explicitly designed

---

## 10. Persistence Model

Suggested high-level tables:

### 10.1 `market_bars`
Stores raw normalized market input
- id
- ts
- instrument
- open
- high
- low
- close
- vwap
- major_news
- ingest metadata

### 10.2 `session_snapshots`
Stores session evaluation state
- id
- session_day
- local_ts
- in_or_window
- eligible_trade_window
- bar_closed

### 10.3 `strategy_decisions`
Stores ORB/CRT review outcomes
- id
- strategy_name
- phase
- fired
- decision_json
- session_snapshot_id
- market_bar_id
- created_at

### 10.4 `routing_outcomes`
Stores strategy precedence results
- id
- market_bar_id
- orb_phase
- orb_eligible
- crt_eligible
- crt_phase
- route_phase
- surfaced_count
- surfaced_strategies
- session_snapshot_id
- created_at

### 10.5 `alert_events`
Stores surfaced alert payloads
- id
- alert_id
- strategy_name
- session_day
- instrument
- direction
- entry
- stop
- target
- provisional
- qualification_basis
- dedupe_key
- surfaced_at

### 10.6 `alert_delivery_attempts`
Stores each delivery attempt
- id
- alert_event_id
- attempt_number
- channel
- delivery_status
- provider_response
- attempted_at

### 10.7 `runtime_configs` (optional)
Stores config/version snapshots
- id
- config_json
- created_at

---

## 11. Observability

The rebuilt system must expose enough observability to support:
- service health checks
- replay/debugging
- audit inspection
- delivery troubleshooting
- shadow-run comparison

At minimum:
- structured logs
- persistent audit rows
- health endpoints
- environment/config validation
- migration status visibility

---

## 12. Docker / Deployment Shape

Recommended containers:
- `ingestor`
- `engine`
- `alerter`
- `worker`
- `postgres`

Recommended supporting features:
- shared internal network
- mounted logs only if needed
- env-file configuration
- migration job or startup migration step
- health checks on core services

---

## 13. Build Sequence

## Phase 1 — Foundation
- Docker Compose
- Postgres
- app skeleton
- migrations
- config loading
- health endpoints

## Phase 2 — Ingestion
- webhook receiver
- payload validation
- normalization
- raw bar persistence

## Phase 3 — Session Engine
- Chicago session handling
- OR window
- trade window
- day reset behavior
- closed-bar discipline

## Phase 4 — ORB Engine
- rebuild ORB logic
- verify OR-building and OR disqualification behavior

## Phase 5 — CRT Engine
- rebuild CRT logic
- verify CRT progression
- verify first-alert timing at entry admission

## Phase 6 — Routing
- ORB-first / CRT-secondary gating
- off-hours CRT blocking
- no strategy blending

## Phase 7 — Telegram Delivery
- alerter service
- dedupe
- retries
- delivery persistence

## Phase 8 — Shadow Run
- run rebuilt system beside legacy runtime
- compare decisions and alerts
- cut over only after parity criteria are met

---

## 14. Testing Strategy

The rebuild must include:
- unit tests for session logic
- unit tests for routing logic
- strategy-state progression tests
- alert dedupe tests
- delivery retry tests
- acceptance tests mapped from validated real behavior
- shadow-run parity checks

Acceptance tests should be driven by the separate behavioral test document, not guessed from implementation preference.

---

## 15. Cutover Requirements

Before cutover, the rebuilt system must prove:
- no off-hours false alerts
- ORB builds OR correctly
- ORB disqualification opens CRT correctly
- CRT first alert timing is correct
- no duplicate first alerts
- Telegram delivery is downstream only
- audit trail is complete
- shadow-run comparison is acceptable

---

## 16. Explicit Non-Goals

The rebuild does not include:
- order placement
- broker execution
- strategy redesign
- FVG active-flow integration
- ORB/CRT hybrid logic
- manual state hidden outside persistence

---

## 17. First Implementation Rule

The new implementation must not begin from “what feels cleaner.”
It must begin from:
1. behavioral invariants
2. acceptance tests
3. proven runtime behavior
4. only then architecture and code design