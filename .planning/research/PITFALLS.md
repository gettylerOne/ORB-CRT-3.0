# Pitfalls Research

**Domain:** Containerized Python trading alert system — behavioral rebuild with Docker Compose, PostgreSQL, and Telegram delivery
**Researched:** 2026-03-24
**Confidence:** HIGH (timezone, Docker startup, Alembic migration), MEDIUM (shadow-run comparison gaps, service coupling), HIGH (CRT timing — from project invariants)

---

## Critical Pitfalls

### Pitfall 1: CRT First-Alert Timing Regression

**What goes wrong:**
The CRT first alert fires at the wrong state — either too early (pre-admission intermediate states) or too late (retrospective states like `target_reached` or `crt_progress_checkpoint_failed`). This was a previously-fixed bug in the legacy system. A rebuild that reimplements rather than ports `crt_live_detector.py` from scratch is the most common path to reintroducing it.

**Why it happens:**
Developers rebuilding state machine logic commonly conflate "logged states" with "alert-surfacing states." When integrating the CRT detector into a new async service architecture, the temptation is to route all non-null CRT state transitions to the alerter. This produces alerts on follow-up states that should be audit-only. The timing constraint — fire only at `crt_entry_admitted_waiting_progress` — is not obvious from the state names alone and requires understanding the governed invariant.

**How to avoid:**
- Port `crt_live_detector.py` as a whole unit. Do not reimimplement CRT entry logic from scratch.
- Add a dedicated unit test that asserts: `target_reached`, `early_progress_checkpoint`, `crt_waiting_progress_checkpoint`, `crt_progress_checkpoint_failed`, and `crt_stopped_before_qualification` do NOT trigger a first-alert surface event.
- Behavioral invariants 12 and 13 must be encoded as explicit guard assertions in the alerting path, not just documentation.
- Acceptance test C3 and C4 must pass in CI before any CRT code is merged.

**Warning signs:**
- Test case C4 fails: a second "initial" alert fires after the first one.
- Shadow-run shows new system fires CRT alerts 1–3 bars later than legacy (retrospective states).
- Shadow-run shows new system fires CRT alerts at intermediate states that legacy suppresses.

**Phase to address:** Infrastructure scaffold (port `crt_live_detector.py` intact) + dedicated acceptance test phase before shadow-run.

---

### Pitfall 2: Timezone Handling — Container Default UTC Silently Breaks Chicago Session

**What goes wrong:**
Python containers default to UTC. All `datetime.now()` or `datetime.utcnow()` calls return UTC, but Chicago-session logic (OR window 08:30–08:45 CT, trade window open/close) is governed in `America/Chicago`. When the container TZ is not explicitly set and the application code uses naive datetimes, session boundaries are off by 5 or 6 hours depending on DST. This does not crash — it produces wrong but plausible-looking results: bars are processed, alerts are suppressed at the wrong times, and the OR window fires at the wrong clock value.

**Why it happens:**
Python slim base images (`python:3.11-slim`) ship without `tzdata` installed and without `TZ` environment variable set. Setting `TZ=America/Chicago` in `docker-compose.yml` silently does nothing on slim images unless `tzdata` is also installed in the Dockerfile. Developers often assume `TZ` env is sufficient.

**How to avoid:**
- In the Dockerfile for every service that touches time: `RUN apt-get install -y tzdata` and `ENV TZ=America/Chicago`.
- Use `zoneinfo` (Python 3.9+) with named timezone `America/Chicago` — never bare `datetime.now()` for any session comparison.
- Store all timestamps in PostgreSQL as `TIMESTAMPTZ` (not `TIMESTAMP`). Retrieve and convert to `America/Chicago` for session evaluation.
- Add a container startup assertion: log `datetime.now(ZoneInfo("America/Chicago"))` at boot and verify it displays the correct Chicago time in test environments.
- Avoid pytz `.replace(tzinfo=...)` — use `.localize()` or switch to `zoneinfo` which handles this correctly by default.

**Warning signs:**
- Session tests A1/A2/A3 fail in the containerized environment but pass when running locally outside Docker.
- Acceptance test A2 fails: bars arriving at 08:32 CT are not seen as OR-window bars.
- Alert timestamps in PostgreSQL are 5–6 hours off from expected Chicago time.

**Phase to address:** Docker infrastructure scaffold — Day 1 Dockerfile configuration before any service logic is written.

---

### Pitfall 3: Off-Hours CRT Activation via Generic ORB Inactivity

**What goes wrong:**
The router allows CRT to become eligible when ORB is in `outside_trade_window` state. This was a previously-fixed bug in the legacy system (noted explicitly in PROJECT.md). A rebuild that generalizes "ORB not primary → CRT eligible" will reintroduce it. The result: CRT alerts fire during off-hours when no governed session is active, producing false alerts with no legitimate trading context.

**Why it happens:**
When rebuilding routing logic, developers read the CRT eligibility rule as "CRT is secondary to ORB" and implement it as a simple branch: `if not orb_primary: activate_crt`. This is wrong. CRT eligibility requires a same-day ORB disqualification state (`or_width_invalid` or equivalent) inside the governed session window — not just any ORB inactivity.

**How to avoid:**
- Routing invariants 9 and 10 must be implemented as explicit conditional guards: CRT eligibility is gated on `(same_day_orb_disqualification AND inside_eligible_trade_window)` — two conditions, both required.
- Port `strategy_router.py` intact before any refactoring.
- Acceptance test B3 must be a regression test that runs on every commit: "Generic ORB inactivity does NOT enable CRT."
- The acceptance test must inject an `outside_trade_window` ORB state and assert CRT eligibility is `False`.

**Warning signs:**
- Acceptance test B3 fails.
- Shadow-run shows new system produces CRT reviews during hours when legacy shows CRT blocked.
- Audit log shows `crt_eligible: true` on records where `session_state` is off-hours.

**Phase to address:** Strategy router implementation phase — before any end-to-end testing.

---

### Pitfall 4: Alert Deduplication Race Condition Under Concurrent Processing

**What goes wrong:**
Two workers or async coroutines process the same bar or same CRT setup simultaneously. Both read the database state before either writes, both conclude "no first-alert exists for this setup," both insert a first-alert record, and both trigger a Telegram delivery. The user receives duplicate alerts for the same setup.

**Why it happens:**
The deduplication check is a read-then-write pattern: `SELECT` for existing alert → if none exists, `INSERT`. Under concurrent execution (two bar-processing workers, or an async framework with concurrent coroutines), the `SELECT` on both sides returns empty before either `INSERT` commits. Both inserts succeed unless protected by a database-level constraint.

**How to avoid:**
- Add a `UNIQUE` constraint on `(setup_id, alert_type, strategy)` in the `alerts` table — this is the deduplication ground truth, not application-level checks.
- Use PostgreSQL `INSERT ... ON CONFLICT DO NOTHING` for first-alert inserts. The application reads the conflict result to decide whether to proceed with Telegram delivery.
- Do not rely on in-memory dedup state (e.g., a Python `set` of seen `alert_id`s) across service restarts — that state is lost on container restart.
- In the legacy system, dedup is in `crt_live_detector.py` via `alert_id`. In the rebuild, the database unique constraint is the authoritative guard; the application-level check is defense-in-depth only.
- Acceptance test C5 must verify no duplicate first-alert on repeated bar processing for the same setup.

**Warning signs:**
- Telegram delivers the same alert twice in rapid succession.
- Database shows two rows with identical `setup_id` and `alert_type`.
- Race condition only manifests under load or when the bar arrives near the end of a processing cycle.

**Phase to address:** PostgreSQL schema design phase — UNIQUE constraint must be in the initial schema, not added later.

---

### Pitfall 5: Alembic Migration Chain Corruption and Non-Reversible Downgrade Risk

**What goes wrong:**
Two failure modes:
1. The migration chain breaks because a migration file was edited after being applied (its revision hash changes, Alembic can't locate it, and `alembic upgrade head` fails with "Can't locate revision identified by...").
2. A downgrade migration silently drops a table that contains data, causing permanent data loss with no recovery path.

**Why it happens:**
In development, it is common to tweak a just-generated migration file and re-run it without creating a new revision. This corrupts the chain for any environment that already applied the original. Downgrade risk is underestimated: Alembic `downgrade` will drop tables/columns if the upgrade added them, and this is irreversible.

**How to avoid:**
- Treat migration files as immutable once applied to any shared environment (dev, test, shadow, or production). Always generate a new revision to make schema changes.
- Never run `alembic downgrade` in production. The rollback strategy for failed migrations is a forward-fix migration, not a downgrade.
- Run `alembic upgrade head` as a dedicated startup step in the Docker entrypoint, not inline with the main service. Use a separate `migrator` container or init container pattern to ensure migrations complete before services start.
- Add `alembic current` output to service startup logs so migration state is always visible.
- Lock concurrent migration execution: if multiple containers start simultaneously, only one should run migrations. Use PostgreSQL advisory locks or a `try/except` on the `alembic_version` table write.

**Warning signs:**
- `alembic current` shows a revision ID that does not match any file in `migrations/versions/`.
- Service fails to start with `Can't locate revision` error.
- Two containers log "running migrations" simultaneously at startup.

**Phase to address:** Docker Compose infrastructure scaffold — migration entrypoint pattern must be established before schema work begins.

---

### Pitfall 6: Docker Compose `depends_on` Without Healthcheck — PostgreSQL Not Ready

**What goes wrong:**
Services start before PostgreSQL is ready to accept connections. The Python ingestor or engine service attempts a database connection during startup, gets a connection refused error, crashes, and Docker Compose either does not restart it or restarts it in a tight loop. On slower machines or CI environments this is consistent; on fast machines it manifests intermittently.

**Why it happens:**
`depends_on: postgres` with no `condition: service_healthy` only waits until the PostgreSQL container is running, not until it is ready. PostgreSQL takes several seconds to initialize its data directory on first run. The common fix of adding a `sleep` in the entrypoint is fragile and not portable.

**How to avoid:**
- Configure a PostgreSQL healthcheck in `docker-compose.yml`:
  ```yaml
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
    interval: 5s
    timeout: 5s
    retries: 5
    start_period: 10s
  ```
- Use `depends_on: condition: service_healthy` on every service that connects to PostgreSQL.
- The `start_period: 10s` is required — without it, healthchecks begin immediately, PostgreSQL fails them before initialization completes, and the service is marked unhealthy before retries run.
- Add connection retry logic in Python service startup (e.g., retry with backoff for 30 seconds) as defense-in-depth even with healthchecks.

**Warning signs:**
- Services start cleanly on a warm system but fail on fresh `docker compose up --build`.
- Log shows `connection refused` or `FATAL: the database system is starting up` immediately at service start.
- The issue disappears with `sleep 5` added to entrypoints (masking the root cause).

**Phase to address:** Docker Compose infrastructure scaffold — healthcheck must be in place before any service startup code is tested.

---

### Pitfall 7: Strategy Decision Logic Leaking into Delivery Layer

**What goes wrong:**
The Telegram alerter service starts making decisions about which alerts to deliver based on alert content — filtering by strategy type, checking if a setup is "valid," or re-evaluating session state. The strategy engine's decisions are overridden by the delivery layer. Invariant 15 is violated: Telegram becomes a decision engine rather than a delivery pipe.

**Why it happens:**
When building the Telegram alerter, developers add filters to "clean up" or "sanity check" outgoing messages. These filters are intended as safety nets but they encode strategy logic (e.g., "don't send CRT alerts if session looks off") in a layer that should have no awareness of strategy rules.

**How to avoid:**
- The alerter service must only receive pre-qualified alert records from the database with explicit lifecycle state `surfaced`. It reads them and delivers them — no content-based filtering.
- The alerter must not query session state, strategy state, or bar history.
- The service boundary is enforced at the database lifecycle column: `delivery_pending` records are fetched, delivered, and marked `delivered` or `failed`. The alerter never decides whether a record should be `delivery_pending` — that decision is made upstream.
- Code review rule: any conditional logic in the alerter that references strategy names, session windows, or entry/stop/target values is a coupling violation.

**Warning signs:**
- The alerter service imports from any module in the strategy engine or session clock.
- Acceptance test D3 fails: an alert the engine marked as unsurfaced still reaches Telegram.
- Alert delivery count in the database does not match Telegram received count in ways that can't be explained by retries.

**Phase to address:** Service decomposition phase — service boundaries must be defined and enforced at the interface level before implementation.

---

### Pitfall 8: Shadow-Run Comparison Gaps — Incomplete Parity Check

**What goes wrong:**
The shadow-run compares only alert surface events (did an alert fire?) but misses comparison of suppression reasons. The new system appears to match the legacy system for "alerts fired" but silently differs on "why alerts were suppressed" — a CRT setup was blocked for a different reason in the new system, or the routing outcome label changed. These gaps allow behavioral drift to pass the shadow-run gate and survive to cutover.

**Why it happens:**
Shadow-run implementations commonly compare outputs (alerts delivered) rather than decision paths (routing outcomes, suppression reasons). Since suppressed events produce no user-visible output, they are easy to omit from comparison logic. The result is a parity check that is structurally incomplete.

**How to avoid:**
- The shadow-run comparator must compare routing outcomes, not just alert counts. For every bar processed by both systems:
  - ORB state must match
  - CRT eligibility must match
  - Surfaced/suppressed must match
  - If surfaced, `alert_id` derivation logic must produce consistent identifiers
- Use the JSONL audit log from the legacy system as the ground truth for comparison — it already records every decision path.
- Acceptance tests F1–F5 must be automated shadow-run assertions, not manual spot-checks.
- The shadow-run gate (invariant 24) must require all five F-series tests to pass, not just F5 ("no regression cutover rule").

**Warning signs:**
- F-series acceptance tests pass for F5 but no one has run F1–F4 systematically.
- Shadow-run comparison only queries the `alerts` table, not the `audit_events` table.
- The old and new systems produce the same alert count over a week but disagree on individual bar decisions.

**Phase to address:** Shadow-run implementation phase — comparison logic must be defined before shadow-run is enabled, and F1–F4 must be written as automated assertions.

---

### Pitfall 9: Environment-Specific Secret or Config Leakage

**What goes wrong:**
A Telegram bot token or PostgreSQL password is hardcoded in a service file, a `docker-compose.yml`, or committed to version control. In a dev/shadow/live environment separation model, the wrong token gets used in the wrong environment — a shadow-run alert goes to the live Telegram channel, or live credentials are used in a test that corrupts production data.

**Why it happens:**
Early in development, hardcoding credentials is fast and "temporary." Temporary becomes permanent. Additionally, `docker-compose.yml` files that reference `.env` variables sometimes have fallback defaults inline (`${TELEGRAM_TOKEN:-hardcoded_dev_token}`) which get committed.

**How to avoid:**
- Require explicit environment files: `.env.dev`, `.env.test`, `.env.shadow`, `.env.live`. No defaults that fall back to real credentials.
- `docker-compose.yml` must contain no credential values — only variable references like `${POSTGRES_PASSWORD}`.
- Add `.env*` to `.gitignore` from Day 1. Provide `.env.example` with placeholder values.
- Shadow-run must use a separate Telegram bot token and a separate PostgreSQL database — never shared with live.
- Review the compose file before each environment switch: assert which `.env` file is active.

**Warning signs:**
- `docker-compose.yml` contains a token or password string (not a variable reference).
- The `.env` file appears in `git status` as a tracked file.
- Shadow-run alerts appear in the live Telegram channel.

**Phase to address:** Infrastructure scaffold — `.env` pattern and `.gitignore` must be established before any service configuration is written.

---

## Technical Debt Patterns

Shortcuts that seem reasonable but create long-term problems specific to this rebuild.

| Shortcut | Immediate Benefit | Long-term Cost | When Acceptable |
|----------|-------------------|----------------|-----------------|
| Skip UNIQUE constraint on alert table, rely on application-level dedup only | Simpler schema, faster to write | Duplicate alerts survive service restarts or concurrent bar processing; hard to fix retroactively | Never |
| Store timestamps as `TIMESTAMP` (no TZ) in PostgreSQL | Simpler queries | Session boundary comparisons break across DST transitions; silent wrong behavior | Never |
| Run `alembic upgrade head` inline in the main service entrypoint | One fewer container | Race condition when multiple replicas start; migrations run twice; service and migration share failure modes | Never for multi-container deploys |
| Reimplement CRT state machine from scratch rather than porting existing code | Cleaner code structure | High risk of reintroducing fixed bugs (first-alert timing, off-hours activation) | Never during behavioral preserve rebuild |
| In-memory `set` of seen `alert_id`s for dedup | Fast, no DB round-trip | Lost on container restart; invisible dedup failures | Never for production; acceptable in unit tests only |
| Single `.env` file for all environments | Simpler config management | Shadow-run uses live credentials; wrong Telegram channel receives alerts | Never once shadow-run is active |
| `depends_on` without `condition: service_healthy` | Works on fast machines | Intermittent startup failures in CI and on cold boots | Never |

---

## Integration Gotchas

Common mistakes when connecting to external services in this system.

| Integration | Common Mistake | Correct Approach |
|-------------|----------------|------------------|
| Telegram Bot API | Retry on all errors identically, causing exponential retry storms | Distinguish `RetryAfter` (respect the `retry_after` value from the error), `NetworkError` (immediate retry with backoff), and permanent failures (mark as `failed`, do not retry) |
| Telegram Bot API | One bot token shared across dev, shadow, and live environments | Each environment gets its own bot token and dedicated chat ID; shadow-run alerts must not reach the live channel |
| PostgreSQL from Docker | Connect on service start without retry; crash on first refused connection | Retry with exponential backoff for 30s at startup; use `pg_isready` healthcheck before Python services start |
| TradingView webhook bridge | Accept any POST without validation; forward malformed payloads to strategy engine | Validate bar payload schema at ingestion boundary; reject and log invalid payloads before they reach the engine |
| Alembic + PostgreSQL | Run autogenerate on a database with existing tables; blindly apply the generated migration | Review autogenerated migrations manually before applying; autogenerate does not detect all changes correctly (e.g., server defaults, check constraints) |

---

## Performance Traps

This is not a high-traffic system (one bar per minute or less), so most classical performance traps do not apply. The relevant traps are correctness traps that disguise as performance traps.

| Trap | Symptoms | Prevention | When It Breaks |
|------|----------|------------|----------------|
| Full table scan on `alerts` for dedup check | Slow dedup query as alert history grows | Index on `(setup_id, alert_type)` from day one | At ~10,000+ alert records (weeks of production data) |
| Polling the `alerts` table for delivery-pending records without an index on `status` | Worker burns CPU on status scans | Index on `delivery_status` column | At ~1,000 undelivered/failed records |
| Synchronous Telegram delivery blocking bar processing | Bar processing stalls waiting for Telegram HTTP response | Decouple delivery into a separate worker service; bar processing writes to `alerts` table, alerter reads and delivers asynchronously | Every Telegram timeout event |

---

## Security Mistakes

| Mistake | Risk | Prevention |
|---------|------|------------|
| PostgreSQL port exposed on host network in docker-compose.yml | Database reachable from outside Docker network; brute-force / credential exposure | PostgreSQL listens on Docker internal network only; no `ports:` mapping in production compose file |
| Telegram bot token in logs | Token leaked via log scraping or log forwarding | Never log the bot token; log only the last 4 characters for debugging if needed |
| Webhook endpoint accepts any source IP | Spoofed bar data injected from non-TradingView sources | Validate `X-Forwarded-For` or secret header on webhook endpoint; TradingView supports a shared secret in the webhook URL |
| Environment separation by comment only | Developer manually removes "dev" values and forgets | Enforce environment separation via distinct named `.env` files; compose file explicitly references `--env-file` |

---

## "Looks Done But Isn't" Checklist

Things that appear complete but are missing critical pieces — specific to this system.

- [ ] **CRT dedup:** Application-level `alert_id` check is in place — verify the database UNIQUE constraint also exists. Application-level check is lost on restart.
- [ ] **Timezone:** `TZ=America/Chicago` is set in `docker-compose.yml` — verify `tzdata` is also installed in the Dockerfile. The env var does nothing without the tzdata package on slim images.
- [ ] **Shadow-run parity:** Shadow-run is running and producing output — verify F1–F4 comparisons are automated, not just F5. Spot-checking final alert counts is insufficient.
- [ ] **Migration safety:** `alembic upgrade head` runs at container start — verify it uses an init container or dedicated migration service, not the main service entrypoint, to prevent race conditions.
- [ ] **Alert lifecycle:** Delivery is wired to Telegram — verify `delivery_status` transitions (`created → surfaced → delivery_pending → delivered / failed / deduped`) are all persisted, not just `delivered`.
- [ ] **Suppressed events:** Audit log records fired alerts — verify suppressed and blocked decisions (ORB off-hours, CRT blocked during OR window) are also persisted. Invariant 20 requires suppressed paths to be logged.
- [ ] **OR window CRT blocking:** Session clock is ported — verify OR window (08:30–08:45 CT) explicitly blocks CRT, not just through ORB inactivity. These are two separate guards.
- [ ] **Provisional label:** CRT alert payload is structured — verify the `provisional` flag is present in every CRT alert record and surfaced in the Telegram message. It must not be added as a post-processing decoration.
- [ ] **PostgreSQL healthcheck:** `depends_on` is configured for postgres — verify `condition: service_healthy` is used, not the default `condition: service_started`.

---

## Recovery Strategies

When pitfalls occur despite prevention, how to recover.

| Pitfall | Recovery Cost | Recovery Steps |
|---------|---------------|----------------|
| CRT first-alert timing regression discovered in shadow-run | MEDIUM | Stop shadow-run. Do not cut over. Port `crt_live_detector.py` intact and re-run acceptance tests C3 and C4. Shadow-run must restart from the beginning of a trading day. |
| Timezone bug discovered post-deploy (session boundaries wrong) | HIGH | Stop the service. Fix Dockerfile (install tzdata, set TZ). Audit PostgreSQL for alerts fired at wrong times. Create a corrective migration to mark affected alerts with a `timezone_suspect` flag. Resume only after container startup assertion confirms correct Chicago time. |
| Duplicate Telegram alerts caused by dedup race condition | MEDIUM | Add UNIQUE constraint migration immediately. Implement `INSERT ... ON CONFLICT DO NOTHING`. Mark duplicate rows in the database as `deduped`. Notify operator of the affected alert IDs. |
| Alembic migration chain broken (missing revision) | MEDIUM | Do not run `alembic downgrade`. Identify the head revision in the database via `alembic current`. Create a new migration that represents the intended state. Use `alembic stamp` only if absolutely certain the database schema matches what the stamp implies. |
| Shadow-run alerts delivered to live Telegram channel | LOW (no data loss) | Rotate the live Telegram bot token immediately. Notify operator that shadow-run alerts appeared in the live channel. Separate shadow and live `.env` files. Resume shadow-run with the new token. |
| Strategy logic leaking into alerter discovered late | HIGH | Refactor alerter to remove all strategy-aware conditionals. Re-run full acceptance test suite D1–D3. Shadow-run must be restarted to validate the refactored delivery layer. |

---

## Pitfall-to-Phase Mapping

How roadmap phases should address these pitfalls.

| Pitfall | Prevention Phase | Verification |
|---------|------------------|--------------|
| CRT first-alert timing regression | Strategy engine port phase | Acceptance tests C3 and C4 pass in CI |
| Timezone handling (container UTC default) | Infrastructure scaffold phase | Container startup assertion logs correct Chicago time; A1/A2/A3 pass |
| Off-hours CRT activation via generic ORB inactivity | Strategy router port phase | Acceptance test B3 passes; audit log shows CRT blocked on off-hours bars |
| Alert dedup race condition | PostgreSQL schema design phase | UNIQUE constraint on alert table; C5 passes under concurrent bar replay |
| Alembic migration chain corruption | Infrastructure scaffold phase | Migration entrypoint pattern established; init container used; chain validated in CI |
| Docker Compose depends_on without healthcheck | Infrastructure scaffold phase | `pg_isready` healthcheck + `condition: service_healthy` verified on cold `docker compose up` |
| Strategy logic leaking into delivery layer | Service decomposition phase | Alerter has no imports from strategy/session modules; D3 passes |
| Shadow-run comparison gaps | Shadow-run phase | F1–F4 automated assertions pass, not just F5 |
| Credential/environment leakage | Infrastructure scaffold phase | `.env*` in `.gitignore`; no credentials in `docker-compose.yml`; shadow and live use distinct tokens |

---

## Sources

- [Avoiding flood limits — python-telegram-bot Wiki](https://github.com/python-telegram-bot/python-telegram-bot/wiki/Avoiding-flood-limits)
- [Control startup order — Docker Compose official docs](https://docs.docker.com/compose/how-tos/startup-order/)
- [Docker Compose Service Dependencies with Healthchecks](https://eastondev.com/blog/en/posts/dev/20251217-docker-compose-healthcheck/)
- [How to Fix Docker TimeZone Mismatch](https://oneuptime.com/blog/post/2026-02-08-how-to-fix-docker-timezone-mismatch-between-host-and-container/view)
- [Python timezone conversion production guide](https://thelinuxcode.com/python-timezone-conversion-a-practical-production-ready-guide/)
- [zoneinfo — IANA time zone support (Python 3 docs)](https://docs.python.org/3/library/zoneinfo.html)
- [Alembic migration rollback risk — KodeKloud](https://notes.kodekloud.com/docs/Python-API-Development-with-FastAPI/Database-Migration/Rollback-Alembic/page)
- [Alembic autogenerate branches and merge conflicts 2026](https://johal.in/alembic-autogenerate-branches-python-migrations-merge-conflicts-downgrades-2026-2/)
- [Fixing Race Conditions in PostgreSQL for Financial Systems](https://thedanieldallas.com/thoughts/postgresql-race-conditions)
- [PostgreSQL Locking Trap That Killed Our Production API](https://root.sigsegv.in/posts/postgresql-locking-trap/)
- [Avoid These Common Docker Compose Pitfalls](https://moldstud.com/articles/p-avoid-these-common-docker-compose-pitfalls-tips-and-best-practices)
- [Shadow Testing — DEV Community](https://dev.to/keploy/shadow-testing-ensuring-seamless-software-deployment-3n5d)
- [Microservices antipatterns and pitfalls — O'Reilly](https://www.oreilly.com/content/microservices-antipatterns-and-pitfalls/)
- Project source: `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — 24 governed behavioral invariants (HIGH confidence, primary source)
- Project source: `gsd_handoff/ACCEPTANCE_TEST_CASES.md` — A–F acceptance test cases (HIGH confidence, primary source)

---
*Pitfalls research for: ORB-CRT Live Alert Bot 3.0 — containerized Python behavioral rebuild*
*Researched: 2026-03-24*
