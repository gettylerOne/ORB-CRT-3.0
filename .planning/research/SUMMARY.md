# Project Research Summary

**Project:** ORB-CRT Live Alert Bot 3.0
**Domain:** Containerized Python trading alert delivery system — behavioral rebuild with Docker Compose, PostgreSQL, and Telegram
**Researched:** 2026-03-24
**Confidence:** HIGH

## Executive Summary

ORB-CRT 3.0 is a governed behavioral rebuild of a live trading alert system, not a greenfield product. The governing constraint is behavioral parity: the new containerized system must reproduce the exact decision logic of the legacy `live_runner.py` without any drift, then pass a shadow-run validation before cutover. This framing drives every architectural and sequencing decision. The correct approach is to port existing, proven strategy modules (`session_clock.py`, `orb_live_detector.py`, `crt_live_detector.py`, `strategy_router.py`) intact into a four-service Docker Compose architecture, add PostgreSQL persistence and a structured delivery lifecycle, and validate each layer incrementally before advancing.

The recommended stack is Python 3.12 + PostgreSQL 16 + Docker Compose v2, using psycopg3 (sync, with `ConnectionPool`) for the ingestor/engine/worker services and `python-telegram-bot` v22 (async, in an isolated alerter container) for Telegram delivery. SQLAlchemy 2.0 + Alembic handle the ORM and migrations. The most important architectural decision is keeping strategy logic entirely inside the engine service — no strategy awareness in the alerter — and running all migrations via a dedicated init container rather than inside application startup. The shadow-run is a first-class design requirement, not an afterthought, and must be architected from Phase 1.

The three highest risks are: (1) silently reintroducing previously-fixed behavioral bugs by reimplementing strategy modules rather than porting them; (2) timezone misconfiguration causing wrong Chicago session boundaries inside Docker containers (a silent correctness failure); and (3) allowing strategy decision logic to bleed into the alerter service. All three are fully preventable with explicit acceptance tests (A–F test cases) gating each phase and a complete shadow-run comparison that checks routing outcomes and suppression reasons, not just alert counts.

---

## Key Findings

### Recommended Stack

The stack is fully settled with high confidence. Python 3.12 (stable LTS target) + PostgreSQL 16 (LTS with built-in `pg_isready` healthcheck) + Docker Compose v2 plugin (not deprecated v1) form the foundation. psycopg3 (`psycopg[binary,pool]` 3.3.x) with sync `ConnectionPool` is the correct DB driver for the synchronous ingestor/engine/worker services — asyncpg is excluded because it is async-only and incompatible with the existing stdlib HTTP server. SQLAlchemy 2.0.x (pinned `<2.1` to exclude the 2.1.0b1 beta) provides the ORM and Alembic autogenerate target. The alerter service is the one async island: isolated in its own container, it runs its own asyncio event loop for `python-telegram-bot` v22. No other service uses asyncio.

Delivery retry is handled by `tenacity` 9.1.x with `wait_exponential_jitter` — no manual retry loops. Configuration is handled by `pydantic-settings` 2.13.x — no `os.getenv` with fallback defaults for secrets. There is no Redis, no Celery, no message queue: the outbox pattern (polling `alert_events` table for `status = 'created'` rows) is correct for this alert volume.

**Core technologies:**
- Python 3.12: Runtime for all services — mature Docker images, full psycopg3/SQLAlchemy support
- PostgreSQL 16: Primary persistence, alert lifecycle, audit log — LTS, built-in `pg_isready` healthcheck
- Docker Compose v2 plugin: Multi-service orchestration — `depends_on: condition: service_healthy` for startup ordering
- psycopg3 (`psycopg[binary,pool]` 3.3.x): Sync connection pool — correct for stdlib HTTP services; asyncpg explicitly excluded
- SQLAlchemy 2.0.x (pin `<2.1`): ORM + query layer — enables Alembic autogenerate migrations; do not use 2.1.x beta
- Alembic 1.18.x: Schema migrations — day-one requirement; `alembic upgrade head` in dedicated init container
- `python-telegram-bot` 22.x: Telegram delivery (alerter service only) — fully async, correct for isolated container
- `tenacity` 9.1.x: Retry with exponential backoff + jitter — never write manual retry loops
- `pydantic-settings` 2.13.x: `.env`-based config with type validation — no defaults for secrets; fail-fast at startup

### Expected Features

The milestone target is "shadow-run-ready" — not cutover. The system must pass acceptance tests A–F before shadow-run begins, and cutover only after shadow parity is confirmed. Every feature below directly supports this gate.

**Must have (table stakes — required for shadow-run-ready milestone):**
- Stable `alert_id` across all layers — dedup and shadow comparison both require a deterministic per-setup identity
- Explicit alert lifecycle states (`created → surfaced → delivery_pending → delivered / failed / suppressed / deduped`) in the database — not inferred from logs
- Suppression logging as first-class rows — required for shadow comparison; invariant 20 mandates it
- Per-bar routing trace — required for shadow divergence analysis (invariant 11)
- At-least-once Telegram delivery with idempotent dedup — `alert_id` is the idempotency key; DB UNIQUE constraint is the guard
- Exponential backoff with max-retry cap — `tenacity`; after max retries, state = `failed`
- PostgreSQL schema with Alembic migrations from day one — first table creation must be a migration
- Environment separation (`.env.dev`, `.env.test`, `.env.shadow`, `.env.live`) — no hardcoded credentials
- Health endpoints (liveness + readiness) on every service — required for operational confidence
- CRT provisional label on every CRT alert — labeled in DB row, Telegram message, and shadow output; invariant 17
- No duplicate first-alert per setup — DB UNIQUE constraint + `INSERT ... ON CONFLICT DO NOTHING`
- Acceptance test suite A–F passing — gate before shadow-run

**Should have (required for cutover gate, after shadow-run-ready):**
- Shadow-run mode with side-by-side decision comparison — `docker-compose.shadow.yml` override; shadow engine + alerter-shadow (no Telegram send)
- Parity report / cutover verdict — per-bar diff report; PASS = zero critical divergences; cutover gate signal

**Defer (post-cutover operational improvements):**
- Structured suppression taxonomy (enum reasons for `off_hours`, `or_window`, `crt_not_eligible`, `deduped`, etc.)
- Delivery attempt log with per-retry rows in a separate `delivery_attempts` table
- Dead-letter query interface

**Explicit anti-features (not building):**
- Trade execution or order placement
- Telegram as a bidirectional decision channel
- Strategy blending (ORB + CRT hybrid signals)
- FVG in active live routing
- Multi-channel delivery (Discord, email, webhooks)
- Real-time dashboard or UI
- Dynamic strategy parameter tuning via API

### Architecture Approach

The system is a linear four-service pipeline: ingestor (TradingView webhook receiver) → engine (session clock + ORB/CRT evaluation + routing) → alerter (Telegram delivery + lifecycle state machine) + worker (retry and housekeeping), all backed by a shared PostgreSQL instance. Services communicate via HTTP on the Docker internal network — ingestor POSTs to engine, engine POSTs to alerter. Worker communicates with the alerter only via the shared `alert_events` table; there is no direct HTTP between them. The key structural rule: strategy logic lives exclusively inside the engine. The alerter has no awareness of strategy names, session windows, or CRT phase — it only reads `surfaced` lifecycle records and delivers them.

**Major components:**
1. `ingestor` — Receives TradingView webhook, validates payload shape (Pydantic), normalizes bar contract, persists to `market_bars`, forwards to engine via HTTP POST. No strategy logic, no Telegram.
2. `engine` — Hosts ported strategy modules (`session_clock.py`, `orb_live_detector.py`, `crt_live_detector.py`, `strategy_router.py`) as internal Python modules. Evaluates session state, ORB phase, CRT phase, and routing outcome per bar. Persists `session_snapshots`, `strategy_decisions`, `routing_outcomes`. Posts to alerter when an alert surfaces.
3. `alerter` — Receives surfaced alerts, formats Telegram message, checks dedup against `alert_events`, sends with retry (tenacity), updates delivery lifecycle. Isolated asyncio container. The only async service.
4. `worker` — Polling thread (no asyncio, no Redis): queries `alert_delivery_attempts WHERE status = failed` and retries Telegram directly. Runs `alembic upgrade head` as the first step before its polling loop starts, making it the migration init point.
5. `postgres` — Shared persistence. Schema: `market_bars`, `session_snapshots`, `strategy_decisions`, `routing_outcomes`, `alert_events`, `alert_delivery_attempts`. All services use psycopg3 sync `ConnectionPool` against the same instance.

**Key patterns:**
- HTTP-over-internal-network for synchronous service handoff (not shared-DB polling, not a message queue)
- Strategy modules ported as engine-internal Python modules (not a separate strategy service)
- Alert lifecycle state machine in alerter with all state transitions persisted
- Migrations as a dedicated one-shot service with `condition: service_completed_successfully` (not inside app startup)
- Shadow mode as a Compose override file (`docker-compose.shadow.yml`) adding shadow engine + alerter-shadow, not a separate stack

### Critical Pitfalls

1. **CRT first-alert timing regression** — Port `crt_live_detector.py` intact; do NOT reimplement CRT from scratch. Add explicit unit tests that assert `target_reached`, `early_progress_checkpoint`, and retrospective states do NOT trigger a first-alert surface event. Acceptance tests C3 and C4 must pass in CI before any CRT code is merged.

2. **Timezone misconfiguration silently breaking Chicago session** — Install `tzdata` in every service Dockerfile and set `TZ=America/Chicago`; the env var alone does nothing on slim images without the package. Use `zoneinfo` with named `America/Chicago`; never bare `datetime.now()`. Store all timestamps as `TIMESTAMPTZ` in PostgreSQL. Add a container startup assertion logging the correct Chicago time.

3. **Off-hours CRT activation via generic ORB inactivity** — This was a previously-fixed bug. Port `strategy_router.py` intact. CRT eligibility requires `(same_day_orb_disqualification AND inside_eligible_trade_window)` — two explicit guards, not just "ORB inactive." Acceptance test B3 is a regression test that must run on every commit.

4. **Alert dedup race condition under concurrent processing** — Add a DB UNIQUE constraint on `(setup_id, alert_type, strategy)` in the `alert_events` table from day one. Use `INSERT ... ON CONFLICT DO NOTHING`. Do not rely on in-memory `set`-based dedup across service restarts. This must be in the initial schema, not retrofitted.

5. **Docker Compose `depends_on` without healthcheck** — Use `condition: service_healthy` on every service depending on PostgreSQL, with a `pg_isready` healthcheck including `start_period: 10s`. The default `condition: service_started` causes intermittent startup failures on cold boots and CI. Add Python-side startup connection retry as defense-in-depth.

6. **Shadow-run comparison gaps** — Compare routing outcomes and suppression reasons, not just alert counts. F1–F4 automated assertions must all pass, not just F5. A shadow-run that only checks "did an alert fire?" will miss the most dangerous behavioral drift.

---

## Implications for Roadmap

The architecture research explicitly defines an 8-phase build order that maps directly to dependencies. These phases are the correct sequencing because each is a prerequisite for the next: session governs routing, ORB governs CRT eligibility, and the shadow-run comparison is meaningless before routing produces correct decisions.

### Phase 1: Infrastructure Scaffold
**Rationale:** Every other phase depends on this. PostgreSQL startup ordering, timezone configuration, Alembic migration pattern, `.env` structure, and service health endpoints must all be correct before any service logic is written. Critical pitfalls 2, 5, 6, and 9 are all infrastructure-scaffold failures that cannot be patched later without disruption.
**Delivers:** Docker Compose stack (postgres + 4 service skeletons) with `pg_isready` healthcheck, `condition: service_healthy` startup ordering, `tzdata` in all Dockerfiles, Alembic init container pattern, `.env.dev/.env.test/.env.shadow/.env.live` files, `.gitignore` covering `.env*`, and `/health` endpoints on all services.
**Addresses:** Environment separation, health endpoints, PostgreSQL persistence foundation
**Avoids:** Timezone bug (pitfall 2), Docker startup race (pitfall 5/6), credential leakage (pitfall 9), Alembic corruption (pitfall 5)

### Phase 2: Data Layer (Schema + Migrations)
**Rationale:** No feature can be tested without the database schema. The UNIQUE constraint for dedup (pitfall 4) must be in the initial migration — retrofitting it later is painful and risky. All tables must be created via Alembic from the start.
**Delivers:** Complete initial schema migration: `market_bars`, `session_snapshots`, `strategy_decisions`, `routing_outcomes`, `alert_events` (with all lifecycle state columns and UNIQUE constraint on `setup_id, alert_type, strategy`), `alert_delivery_attempts`. Schema validates at `alembic upgrade head`.
**Uses:** Alembic 1.18.x, SQLAlchemy 2.0.x, psycopg3 `postgresql+psycopg` dialect
**Avoids:** Dedup race condition (pitfall 4), Alembic chain corruption (pitfall 5)

### Phase 3: Ingestion Service
**Rationale:** The ingestor is the system's entry point and has no strategy dependencies. It can be built and tested in isolation against the engine stub (engine returns 200 without processing). Validating the bar contract early prevents malformed payloads from reaching the engine.
**Delivers:** Ingestor service: TradingView webhook endpoint, Pydantic bar contract validation, bar normalization, `market_bars` persistence, HTTP forward to engine stub. Rejection of malformed payloads with 422.
**Implements:** Ingestion layer component
**Avoids:** Malformed payload propagation

### Phase 4: Session Engine
**Rationale:** Session clock is the outermost gate that governs all strategy evaluation. Off-hours suppression and OR-window logic must be correct before ORB or CRT evaluation is layered on top. Timezone pitfall (pitfall 2) must already be resolved in Phase 1 for this phase to produce correct results.
**Delivers:** `session_clock.py` ported into engine. Chicago session logic unit-tested. `session_snapshots` persistence. Off-hours suppression wired and audited. Acceptance tests A1–A3 passing.
**Addresses:** Session state persistence, off-hours suppression logging
**Avoids:** Timezone drift (pitfall 2), session state shared via DB polling (architecture anti-pattern 2)

### Phase 5: ORB Engine
**Rationale:** ORB evaluation is the primary strategy and must be complete and stable before CRT eligibility is wired. ORB disqualification states are the inputs to CRT routing — without correct ORB output, CRT eligibility cannot be tested.
**Delivers:** `orb_live_detector.py` ported into engine. OR building and disqualification states unit-tested. `strategy_decisions` persistence for ORB. Acceptance tests B1–B2 passing.
**Implements:** Strategy layer ORB component

### Phase 6: CRT Engine + Router
**Rationale:** CRT and routing are developed together because the router's whitelist of ORB disqualification states is what gates CRT. These cannot be tested independently — the "off-hours CRT activation" bug (pitfall 3) only manifests when the router wires the two together. This is also the phase where the first-alert timing regression risk (pitfall 1) is highest.
**Delivers:** `crt_live_detector.py` and `strategy_router.py` ported into engine. CRT progression states unit-tested. First-alert timing invariant explicitly guarded. Router ORB-primary/CRT-secondary gating wired with explicit disqualification state whitelist. `strategy_decisions` and `routing_outcomes` persistence. Acceptance tests B3, C1–C5 passing in CI.
**Avoids:** CRT first-alert timing regression (pitfall 1), off-hours CRT activation (pitfall 3), strategy logic in delivery layer (pitfall 7)

### Phase 7: Alerter + Worker + Delivery Lifecycle
**Rationale:** The alerter is functionally dependent on Phase 6 producing surfaced alerts, but its code is independent of strategy modules. The delivery lifecycle state machine, idempotent dedup, Telegram send with tenacity retry, and worker retry handler are built here. The UNIQUE constraint from Phase 2 makes dedup atomic.
**Delivers:** Alerter service: alert lifecycle state machine (`created → surfaced → delivery_pending → delivered / failed / deduped`), Telegram formatter with CRT provisional label, `python-telegram-bot` v22 async send, tenacity retry with `wait_exponential_jitter`, dedup check via `INSERT ... ON CONFLICT DO NOTHING`. Worker service: polling retry handler, housekeeping. Dead-letter visibility via DB query. Acceptance tests D1–D3, E1 passing.
**Addresses:** Idempotent delivery, at-least-once delivery, CRT provisional label, dead-letter visibility
**Avoids:** Strategy logic in alerter (pitfall 7), dedup race condition (pitfall 4)

### Phase 8: Shadow-Run + Acceptance Gate
**Rationale:** Shadow-run is the cutover gate. It cannot begin until Phases 4–7 produce correct decisions — comparing nonsense against the legacy system is worthless. The comparator must check routing outcomes and suppression reasons (not just alert counts) to avoid pitfall 8.
**Delivers:** `docker-compose.shadow.yml` override with shadow engine + alerter-shadow (Telegram disabled). Shadow comparator job reading both production and shadow `routing_outcomes` and `alert_events` tables. Per-bar diff report with MATCH/DIVERGE classification. Parity verdict (PASS = zero critical divergences). Full A–F acceptance test suite passing. F1–F4 automated assertions (not just F5).
**Addresses:** Shadow-run comparison tool, parity report, cutover verdict
**Avoids:** Shadow-run comparison gaps (pitfall 8), shadow credentials leaking to live channel (pitfall 9)

### Phase Ordering Rationale

- **Infrastructure before data before logic:** Docker startup correctness (Phase 1) and schema integrity (Phase 2) are prerequisites for every subsequent phase. Retrofitting either is high-cost.
- **Session before ORB before CRT before routing:** These have a strict dependency chain — each evaluates within the context established by the prior. Testing out of order produces false confidence.
- **Alerter after routing, not before:** The alerter can be coded independently but cannot be validated until Phase 6 produces surfaced alerts.
- **Shadow-run last:** Comparison against the legacy system is only meaningful when the new system produces correct decisions across the full decision path.
- **Ports before rewrites:** Strategy modules are ported intact in all phases. Refactoring is a post-cutover activity.

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 6 (CRT Engine + Router):** CRT state machine is the highest-risk component; detailed review of `crt_live_detector.py` internal state transitions required before implementation begins. The first-alert timing invariants (12 and 13) need explicit test encoding.
- **Phase 8 (Shadow-Run):** Shadow comparator query design needs careful schema planning — specifically how production and shadow tables are keyed for the per-bar JOIN. This needs a concrete query design before Phase 8 begins.

Phases with standard patterns (skip research-phase):
- **Phase 1 (Infrastructure):** Docker Compose healthcheck patterns and Alembic init container patterns are well-documented and verified. No additional research needed.
- **Phase 3 (Ingestion):** Pydantic validation and stdlib HTTP webhook handling are straightforward. No novel patterns.
- **Phase 7 (Alerter/Worker):** `python-telegram-bot` v22 async pattern and tenacity retry are well-documented. The delivery lifecycle state machine is fully specified in FEATURES.md and ARCHITECTURE.md.

---

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | All technology choices verified against official sources and PyPI current versions. Version pins confirmed. No speculative choices. |
| Features | HIGH | Feature set is directly derived from 24 governing behavioral invariants and explicit project constraints. Not inferred — specified. |
| Architecture | HIGH | Architecture derived from existing TDS.md and BEHAVIORAL_INVARIANTS.md. Service boundaries and data flows are specified, not designed from scratch. |
| Pitfalls | HIGH | Critical pitfalls 1, 2, 3 are historically proven failures in this specific system (previously-fixed bugs). Pitfalls 4–6 are verified against official Docker Compose and PostgreSQL documentation. |

**Overall confidence:** HIGH

### Gaps to Address

- **Shadow comparator query design:** The exact SQL joining production and shadow `routing_outcomes` on `(bar_timestamp, instrument)` has not been written. This is straightforward in concept but needs a concrete schema decision (separate `shadow_` prefixed tables vs. a `shadow_schema` vs. a `run_id` column) before Phase 8 planning.
- **Ingestor-to-shadow-engine dual-posting mechanism:** ARCHITECTURE.md specifies ingestor posts to both engine and engine-shadow during shadow-run, but the exact mechanism (config-driven list of engine endpoints vs. a fan-out proxy) is unspecified. Needs a design decision in Phase 8 planning.
- **TradingView webhook source validation:** PITFALLS.md flags validating `X-Forwarded-For` or a shared secret header. The exact TradingView webhook authentication mechanism should be confirmed during Phase 3 planning.
- **Worker/alerter retry boundary:** ARCHITECTURE.md notes the worker calls Telegram directly on retry (not via alerter HTTP) to avoid double-dedupe issues. The exact dedup behavior in the worker retry path should be explicitly specified in Phase 7 planning to confirm it does not reintroduce pitfall 4.

---

## Sources

### Primary (HIGH confidence)
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — 24 governing behavioral invariants (primary project constraint source)
- `gsd_handoff/TDS.md` — service definitions, table schema, routing model, build sequence
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md` — A–F acceptance test cases
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md` — proven runtime behaviors
- `.planning/PROJECT.md` — requirements and constraints
- psycopg.org — psycopg 3.3 release, sync `ConnectionPool` docs
- pypi.org — psycopg 3.3.3, tenacity 9.1.4, pydantic-settings 2.13.1 current versions confirmed
- sqlalchemy.org/blog — SQLAlchemy 2.0.44 stable, 2.1.0b1 beta (Jan 2026) — pin to `<2.1`
- alembic.sqlalchemy.org — version 1.18.4 current
- github.com/python-telegram-bot — v20+ fully async confirmed; v22.x current
- docs.docker.com/compose — `depends_on: condition: service_healthy`, networking, startup order

### Secondary (MEDIUM confidence)
- dasroot.net/posts/2026/02 — SQLAlchemy vs asyncpg performance comparison
- fernandoarteaga.dev — psycopg3 vs asyncpg characteristics
- leapcell.io/blog — Celery vs ARQ comparison
- Shadow deployment pattern guides (moss.sh, myshyft.com, microsoft.github.io)
- idempotency and at-least-once delivery patterns (hookdeck.com, latenode.com, medium.com)
- Docker timezone fix (oneuptime.com/blog, thelinuxcode.com)
- Alembic migration rollback risk (kodekloud.com, johal.in)
- PostgreSQL race condition patterns (thedanieldallas.com, root.sigsegv.in)

---
*Research completed: 2026-03-24*
*Ready for roadmap: yes*
