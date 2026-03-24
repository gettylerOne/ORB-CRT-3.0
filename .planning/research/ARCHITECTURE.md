# Architecture Research

**Domain:** Containerized financial alert platform — Docker Compose + Python + PostgreSQL
**Researched:** 2026-03-24
**Confidence:** HIGH (design derived directly from TDS.md, BEHAVIORAL_INVARIANTS.md, and verified Docker Compose patterns)

---

## Standard Architecture

### System Overview

```
External World
  TradingView webhook
        |
        v
+-----------------------------------------------------------------------+
|  INGESTION LAYER                                                      |
|  +------------------+                                                 |
|  |    ingestor       |  HTTP :8001  (webhook receiver)                |
|  |  - validate bar   |                                                |
|  |  - normalize bar  |                                                |
|  |  - persist raw    |                                                |
|  +--------+---------+                                                 |
+-----------|-----------------------------------------------------------+
            |
            | HTTP POST /internal/bar  (Docker internal network)
            v
+-----------------------------------------------------------------------+
|  STRATEGY LAYER                                                       |
|  +------------------+                                                 |
|  |     engine        |  HTTP :8002  (internal only)                  |
|  |  - session_clock  |                                                |
|  |  - ORB eval       |                                                |
|  |  - CRT eval       |                                                |
|  |  - routing        |                                                |
|  |  - surface alert  |                                                |
|  +--------+---------+                                                 |
+-----------|-----------------------------------------------------------+
            |
            | HTTP POST /internal/alert  (Docker internal network)
            v
+-----------------------------------------------------------------------+
|  DELIVERY LAYER                                                       |
|  +------------------+    +------------------+                         |
|  |    alerter        |    |     worker        |                        |
|  |  - format message |    |  - retry queue    |                        |
|  |  - send Telegram  |    |  - housekeeping   |                        |
|  |  - dedupe check   |    |  - dead-letter    |                        |
|  |  - persist state  |    +------------------+                         |
|  +------------------+                                                 |
+-----------------------------------------------------------------------+
            |                         |
            |  (all services read/write via psycopg2 / SQLAlchemy)      |
            v                         v
+-----------------------------------------------------------------------+
|  PERSISTENCE LAYER                                                    |
|  +----------------------------------------------------------+         |
|  |                        postgres                           |         |
|  |  market_bars | session_snapshots | strategy_decisions    |         |
|  |  routing_outcomes | alert_events | alert_delivery_attempts|        |
|  +----------------------------------------------------------+         |
+-----------------------------------------------------------------------+
```

### Component Responsibilities

| Component | Responsibility | Boundary (What It Must Not Do) |
|-----------|----------------|-------------------------------|
| ingestor | Receive TradingView webhook, validate payload shape, normalize bar to contract, persist raw ingestion, forward to engine | No strategy decisions, no Telegram |
| engine | Session clock (Chicago), ORB eval, CRT eval, routing/precedence gating, surface alert decisions, persist decisions | No Telegram network calls, no trade execution |
| alerter | Accept surfaced alerts from engine, format Telegram message, send with retry, dedupe via alert_events table, persist delivery lifecycle | No strategy validity decisions |
| worker | Async retry handling, scheduled housekeeping, dead-letter reprocessing, reconciliation jobs | No strategy logic, no webhook handling |
| postgres | Shared persistence for all services: market bars, session snapshots, strategy decisions, routing outcomes, alert events, delivery attempts | No business logic |

---

## Recommended Project Structure

```
orb-crt-3.0/
├── docker-compose.yml          # orchestrates all 5 services
├── docker-compose.shadow.yml   # override for shadow-run mode
├── .env.dev                    # development secrets/config
├── .env.shadow                 # shadow-run config
├── .env.live                   # live config
│
├── services/
│   ├── ingestor/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── app/
│   │       ├── main.py         # FastAPI app, /webhook and /health
│   │       ├── models.py       # Pydantic bar contract validation
│   │       ├── normalizer.py   # payload normalization logic
│   │       └── db.py           # market_bars persistence
│   │
│   ├── engine/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── app/
│   │       ├── main.py         # FastAPI app, /bar and /health
│   │       ├── session_clock.py    # ported from legacy
│   │       ├── orb_live_detector.py # ported from legacy
│   │       ├── crt_live_detector.py # ported from legacy
│   │       ├── strategy_router.py   # ported from legacy
│   │       └── db.py           # session_snapshots, strategy_decisions, routing_outcomes
│   │
│   ├── alerter/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── app/
│   │       ├── main.py         # FastAPI app, /alert and /health
│   │       ├── formatter.py    # Telegram message formatting
│   │       ├── telegram.py     # Telegram Bot API client, retry logic
│   │       ├── deduper.py      # dedupe_key check against alert_events
│   │       └── db.py           # alert_events, alert_delivery_attempts
│   │
│   ├── worker/
│   │   ├── Dockerfile
│   │   ├── requirements.txt
│   │   └── app/
│   │       ├── main.py         # scheduler entrypoint, /health
│   │       ├── retry_handler.py # retry failed delivery_attempts
│   │       └── housekeeping.py  # day-reset, stale record cleanup
│   │
│   └── migrations/
│       ├── Dockerfile          # migration runner image
│       ├── alembic.ini
│       ├── env.py
│       └── versions/           # migration scripts
│
└── tests/
    ├── acceptance/             # A-F test cases from ACCEPTANCE_TEST_CASES.md
    ├── unit/
    │   ├── test_session_clock.py
    │   ├── test_strategy_router.py
    │   ├── test_crt_detector.py
    │   └── test_deduper.py
    └── shadow/                 # shadow-run parity comparison scripts
```

### Structure Rationale

- **services/**: Each service is a self-contained Python application with its own Dockerfile and requirements. This enables independent rebuilds and makes the boundary contract explicit.
- **services/migrations/**: Migrations run as a separate one-shot container (via `depends_on` and `condition: service_completed_successfully`) rather than inside app startup. This decouples schema state from service boot and prevents race conditions.
- **tests/acceptance/**: Acceptance tests are independent of service internals and test the system end-to-end against the invariants defined in BEHAVIORAL_INVARIANTS.md.
- **docker-compose.shadow.yml**: Shadow mode is an override file, not a separate compose stack. It adds a second instance of engine and alerter with different env prefixes, forwarding to shadow-specific tables or a comparison database.

---

## Architectural Patterns

### Pattern 1: HTTP-over-internal-network for service handoff

**What:** ingestor calls engine via `http://engine:8002/bar`. Engine calls alerter via `http://alerter:8003/alert`. All calls stay inside the Docker Compose internal network — no ports are published to the host except ingestor's webhook port.

**When to use:** This system has a linear pipeline: ingest -> evaluate -> deliver. HTTP is appropriate because each step is synchronous (a bar received by ingestor must be evaluated before the next bar can meaningfully arrive) and the failure mode is visible (HTTP 5xx propagates back to ingestor's audit log).

**Why not a message queue:** A message queue (Redis, RabbitMQ, Kafka) adds a broker dependency and complicates local development, debugging, and shadow comparison. For a single-operator low-frequency alert system (one TradingView bar per close, ~200 bars per trading day), the latency benefits of async queuing are irrelevant. Use HTTP and add a queue only if the engine becomes a bottleneck.

**Why not shared-DB-polling:** Having ingestor write a bar and engine poll for new rows couples services through schema details and adds polling latency. HTTP push is simpler, faster, and makes the handoff traceable in logs.

**Trade-offs:** HTTP coupling means ingestor depends on engine availability. Mitigation: ingestor persists the raw bar to `market_bars` before calling engine. If engine is down, the bar is not lost — it is persisted and can be replayed.

### Pattern 2: Shared PostgreSQL for audit and lifecycle state

**What:** All five services connect to the same PostgreSQL instance using separate connection pools. No service owns exclusive tables — the schema is shared, but each service owns its write path (ingestor writes market_bars, engine writes strategy_decisions and routing_outcomes, alerter writes alert_events and delivery_attempts).

**When to use:** The audit and delivery lifecycle requirements explicitly require cross-service visibility. The alerter's dedupe check reads alert_events (which it also wrote). The worker reads delivery_attempts to identify retries. Shared PostgreSQL satisfies these cross-service reads without adding a separate API for each.

**Why not per-service databases:** Per-service databases would require engine to expose a query API for alerter's dedupe, and worker to expose a query API for retry identification. These internal APIs would be more complex than shared read access to a well-defined schema.

**Trade-offs:** Schema migrations must be coordinated (all services must be compatible with the running schema version). Mitigation: migrations run as a pre-start job before any application container starts.

### Pattern 3: Ported strategy logic as engine-internal modules

**What:** The existing `session_clock.py`, `orb_live_detector.py`, `crt_live_detector.py`, and `strategy_router.py` are ported into the engine service as internal Python modules. They are not exposed as separate services, not called over HTTP, and not shared as a library package. The engine is the only service that imports them.

**When to use:** Strategy logic is the behavioral core of this system. The constraint is explicit: governed behavior must not drift. Wrapping it inside one service with no network boundary preserves the existing call structure and minimizes the risk of behavioral change during the rebuild. The engine is effectively a re-homed version of `live_runner.py` with persistence added.

**Why not a separate strategy service:** A strategy service would require serializing and deserializing strategy state (ORB phase, CRT state machine) across a network boundary on every bar. This adds complexity, latency, and new failure modes. The strategy modules are stateful — the CRT detector maintains session-day state across bars. Keeping them inside the engine process avoids the session-state distribution problem entirely.

**Trade-offs:** Engine is the largest service. This is acceptable. Size is not a problem; coupling delivery to strategy logic is.

### Pattern 4: Alert lifecycle state machine in alerter

**What:** When a surfaced alert arrives at alerter, it transitions through explicit lifecycle states persisted in `alert_events`: `created -> surfaced -> delivery_pending -> delivery_attempted -> delivered / failed / suppressed / deduped`. State transitions are written to the database at each step.

**When to use:** Always. The behavioral invariants require that duplicate first alerts cannot fire (invariant 14), Telegram delivery is auditable (invariant 19), and delivery failure is distinguishable from suppression (invariant 20).

**Trade-offs:** More writes per alert. At this system's throughput (single-digit alerts per day), this cost is negligible.

---

## Data Flow

### Primary Flow: Bar to Alert

```
TradingView
  |
  | POST /webhook  (published port, e.g. 8001)
  v
ingestor
  - validate payload shape (Pydantic)
  - normalize to bar contract {ts, open, high, low, close, vwap, major_news}
  - persist to market_bars
  |
  | POST http://engine:8002/bar  (internal Docker network)
  v
engine
  - run session_clock -> session_snapshot
  - persist session_snapshot
  - check eligible_trade_window
    - if outside: log suppression, persist routing_outcome, return
  - run ORB eval -> orb_phase, orb_eligible
  - run router -> crt_eligible determination
  - if crt_eligible: run CRT eval -> crt_phase
  - determine routing_outcome, persist to routing_outcomes
  - if alert should surface:
      - build alert payload
      - persist to alert_events (status: surfaced)
      - POST http://alerter:8003/alert
  - return 200 to ingestor
  |
  | POST http://alerter:8003/alert  (internal Docker network)
  v
alerter
  - check dedupe_key against alert_events (status != deduped)
    - if duplicate: update status to deduped, return
  - update alert_events status to delivery_pending
  - format Telegram message
  - persist delivery_attempt (attempt 1)
  - send to Telegram Bot API
  - on success: update delivery_attempt status, update alert_events to delivered
  - on failure: update delivery_attempt status to failed
      -> worker picks up for retry
```

### Retry Flow: Worker Recovery

```
worker (scheduled poll, e.g. every 60s)
  - query alert_delivery_attempts WHERE status = failed AND attempt_number < max_retries
  - for each: re-send via Telegram Bot API (worker calls Telegram directly, not via alerter HTTP)
  - update delivery_attempt status
  - update alert_events status
```

Note: Worker calls Telegram directly rather than re-POSTing to alerter to avoid double-dedupe issues and to keep retry state self-contained in the worker.

### Shadow-Run Flow

```
TradingView webhook
  |
  +--- POST /webhook -> ingestor (production)
  |         -> engine (production)
  |         -> alerter (production, actual Telegram)
  |
  +--- POST /webhook -> ingestor-shadow (shadow instance)
            -> engine-shadow (shadow instance, shadow DB schema or separate tables)
            -> alerter-shadow (shadow instance, no Telegram send — log only)
            -> shadow_comparator job reads both routing_outcomes tables
               and writes diff report to shadow_comparison table
```

### Key Data Flows Summary

1. **Ingestion:** TradingView -> ingestor -> market_bars (persist) -> engine (forward)
2. **Evaluation:** engine -> session_snapshots, strategy_decisions, routing_outcomes (persist)
3. **Surfacing:** engine -> alert_events (created/surfaced) -> alerter (forward)
4. **Delivery:** alerter -> alert_events (delivery_pending -> delivered/failed) + alert_delivery_attempts
5. **Retry:** worker -> alert_delivery_attempts (failed) -> Telegram -> alert_events (delivered)
6. **Shadow comparison:** shadow engine routing_outcomes vs production routing_outcomes -> diff log

---

## Build Order

The service dependency graph drives build order. Each phase must be stable before the next starts.

```
Phase 1: Foundation
  postgres (must be running)
  migrations (must succeed)
  service skeletons with /health endpoints (all 4 app services)
  config loading (.env validated at startup)

Phase 2: Ingestion
  ingestor webhook receiver
  bar validation and normalization
  market_bars persistence
  (engine stub: /bar endpoint returns 200 without processing)

Phase 3: Session Engine
  session_clock ported into engine
  Chicago session logic tested
  session_snapshots persistence
  trade window and OR window logic verified

Phase 4: ORB Engine
  orb_live_detector ported into engine
  OR building and disqualification states tested
  strategy_decisions persistence for ORB

Phase 5: CRT Engine
  crt_live_detector ported into engine
  CRT progression states tested
  first-alert timing invariant verified
  strategy_decisions persistence for CRT

Phase 6: Routing
  strategy_router ported into engine
  ORB-first / CRT-secondary gating wired
  off-hours CRT blocking verified
  routing_outcomes persistence

Phase 7: Alerter
  alerter /alert endpoint
  alert_events lifecycle state machine
  Telegram formatter and sender
  dedupe check
  alert_delivery_attempts persistence
  worker retry handler

Phase 8: Shadow Run
  docker-compose.shadow.yml override
  shadow engine and alerter instances
  shadow_comparator comparison job
  parity verification against legacy
```

**Dependency notes:**
- Phases 3-6 must be completed and tested in sequence because each depends on the previous (session governs routing, ORB governs CRT eligibility).
- Phase 7 (alerter) is independent of Phases 3-6 in terms of code, but functionally depends on Phase 6 producing surfaced alerts.
- Phase 8 (shadow) cannot begin until Phase 6 routing produces correct decisions — parity comparison against nonsense decisions is worthless.

---

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| Single operator, 1 instrument | Current design is correct. No changes needed. |
| Multiple instruments simultaneously | Engine must support per-instrument session state. The CRT and ORB detectors must be keyed by instrument rather than holding singleton state. This is an internal engine change, not a service topology change. |
| High webhook frequency | ingestor can be scaled horizontally (stateless), but engine cannot unless ORB/CRT state is externalized to PostgreSQL. This is a future concern only. |

**First bottleneck if traffic grows:** Engine session state is in-process. Scaling engine horizontally requires externalizing strategy state to the database. For a single-operator single-instrument system, this is not a concern.

---

## Anti-Patterns

### Anti-Pattern 1: Strategy Logic in the Alerter

**What people do:** Move routing or CRT-eligibility checks into the alerter to simplify the engine's response format.
**Why it's wrong:** Violates behavioral invariant 15 (Telegram is delivery only) and invariant 4 (no strategy blending through delivery). Alerter deciding not to send based on CRT phase is strategy logic dressed as delivery logic.
**Do this instead:** Engine surfaces the alert only when it is actionable. Alerter sends it. The only decision alerter makes is dedupe (has this specific alert_id already been delivered).

### Anti-Pattern 2: Session State Shared via Database Polling

**What people do:** Have ingestor write a bar, engine poll market_bars every N seconds for new rows.
**Why it's wrong:** Introduces polling latency, couples engine to ingestor's schema column names, makes the handoff timing non-deterministic, and loses the synchronous acknowledgment that confirms the bar was received by engine.
**Do this instead:** ingestor POSTs directly to engine after persisting. The HTTP call is synchronous confirmation. The persisted bar is the recovery mechanism if engine is down.

### Anti-Pattern 3: Migrations Inside Application Startup

**What people do:** Call `alembic upgrade head` inside the FastAPI startup event.
**Why it's wrong:** If two service replicas start simultaneously, they race on migrations. If a migration fails, the service starts in an inconsistent state with no clear error surface.
**Do this instead:** Run migrations as a separate Docker Compose service with `condition: service_completed_successfully`. All application services `depends_on` the migration service. This is a well-established pattern with Alembic.

### Anti-Pattern 4: Shadow Mode as a Separate Stack

**What people do:** Maintain a completely separate docker-compose.shadow.yml with full service definitions duplicated.
**Why it's wrong:** Any change to the primary stack must be manually mirrored to the shadow stack. They drift. Shadow stops being a faithful comparison.
**Do this instead:** Use a Compose override file (`docker-compose.shadow.yml`) that adds the shadow service instances on top of the base `docker-compose.yml`. Override only what differs: env variables, service names, and Telegram disable flag.

### Anti-Pattern 5: CRT Eligibility Depending on Generic ORB Inactivity

**What people do (and what was previously a live bug):** Allow CRT to become eligible whenever ORB is not in an active position, including `outside_trade_window`.
**Why it's wrong:** Directly contradicts behavioral invariant 9. Produces off-hours false alerts.
**Do this instead:** The router must maintain an explicit whitelist of ORB disqualification states that open CRT. `outside_trade_window` is not on that list. `or_width_invalid` is. This was already fixed in the legacy system and must be preserved exactly.

---

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| TradingView | Inbound webhook POST to ingestor | Currently routed via ngrok in dev. In production, ingestor must be reachable. Payload shape validated via Pydantic — reject malformed bars with 422 before they reach the engine. |
| Telegram Bot API | Outbound HTTP from alerter (and worker on retry) | Requires TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env. Alerter uses exponential backoff on 429/5xx responses. Worker handles final retry exhaustion. |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| ingestor -> engine | HTTP POST /bar (internal network) | Ingestor must persist bar before calling engine. Engine failure does not lose the bar. |
| engine -> alerter | HTTP POST /alert (internal network) | Engine persists alert_events with status=surfaced before calling alerter. Alerter failure does not lose the alert event. |
| alerter -> worker | Shared PostgreSQL (alert_delivery_attempts table) | Worker polls for failed attempts. No direct HTTP between alerter and worker. |
| all services -> postgres | psycopg2 / SQLAlchemy connection pool | Each service configures its own pool. Migrations run first via separate container. |
| shadow engine -> shadow_comparator | Shared PostgreSQL (separate shadow_ prefixed tables, or shadow schema) | Comparator reads from both production and shadow routing_outcomes and alert_events. |

---

## Shadow-Run Architecture

Shadow mode is a first-class architectural requirement, not a test afterthought. It must be designed in from Phase 1.

### Design

```
docker-compose.yml          -- base stack (production behavior)
docker-compose.shadow.yml   -- override adding:
                               engine-shadow service
                               alerter-shadow service (no Telegram)
                               shadow_comparator service
```

### Shadow Engine

- Same image as engine
- Different env: `SHADOW_MODE=true`, `DB_SCHEMA=shadow` or table prefix `shadow_`
- Receives the same bar via ingestor (ingestor posts to both engine and engine-shadow)
- Writes to shadow_strategy_decisions, shadow_routing_outcomes
- Posts to alerter-shadow

### Shadow Alerter

- Same image as alerter
- `TELEGRAM_ENABLED=false` — formats and dedupes, but does not send
- Writes to shadow_alert_events

### Shadow Comparator

- Scheduled job (worker-class service in shadow compose)
- After each engine processing cycle, reads production routing_outcome and shadow routing_outcome for the same bar (keyed by ts + instrument)
- Compares: orb_phase, crt_eligible, route_phase, surfaced alert count
- Writes diff to `shadow_comparison` table
- On mismatch: logs structured warning with diff payload
- Parity is defined as: zero mismatches over a configurable observation window before cutover is authorized

### Cutover Gate

Shadow parity is not automatic. The operator reviews the shadow_comparison table, confirms acceptable parity across the required test window, and then cuts over by promoting the shadow stack to production (or simply switching the live ingestor to stop dual-posting).

---

## Sources

- TDS.md (gsd_handoff/TDS.md) — service definitions, table schema, routing model, build sequence
- BEHAVIORAL_INVARIANTS.md (gsd_handoff/BEHAVIORAL_INVARIANTS.md) — 24 hard constraints
- CURRENT_PROVEN_BEHAVIOR.md (gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md) — proven runtime behaviors
- [Docker Compose Networking](https://docs.docker.com/compose/how-tos/networking/) — internal DNS resolution, service name as hostname
- [Decoupling database migrations from server startup](https://pythonspeed.com/articles/schema-migrations-server-startup/) — why migrations must not run inside app startup
- [Shadow Deployment Pattern](https://www.myshyft.com/blog/shadow-deployment-pattern/) — shadow deployment implementation guide
- [Docker Compose microservice architecture patterns](https://dev.to/thesius_code_7a136ae718b7/docker-compose-templates-docker-compose-patterns-best-practices-28ee) — Docker Compose best practices

---

*Architecture research for: ORB-CRT 3.0 — Governed Live Alert Bot*
*Researched: 2026-03-24*
