# Feature Research

**Domain:** Containerized governed trading alert delivery system (Python + PostgreSQL + Telegram)
**Researched:** 2026-03-24
**Confidence:** HIGH (project constraints are explicit; patterns are well-established)

---

## Feature Landscape

### Table Stakes (System Is Untrustworthy Without These)

These features are non-negotiable. An operator relying on this system for trade entry signals will lose confidence—or money—if any of these are missing or broken.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Stable alert identity (alert_id) | Without a stable, deterministic identity per setup, deduplication and audit are impossible. Every alert row must carry an ID that survives retries and replays. | LOW | alert_id already exists in legacy crt_live_detector.py — preserve and extend to all alert rows in the DB |
| Explicit delivery lifecycle states | `created → surfaced → delivery_pending → delivered / failed / suppressed / deduped` — without explicit states, the system cannot answer "did this alert actually reach the operator?" | MEDIUM | These states must live in the DB, not inferred from log lines. State transitions must be append-only — never UPDATE a prior state row. |
| At-least-once delivery with idempotent handling | Network failures and Telegram API hiccups are inevitable. The system must retry failed deliveries without sending duplicate messages to the operator. | MEDIUM | Idempotency key = alert_id. Check DB for existing `delivered` state before each send attempt. Telegram's own update_id can be stored as confirmation. |
| Exponential backoff with max-retry cap | Naive immediate retries hammer the Telegram API under failures and can trigger rate limiting. | LOW | 3–5 retries with 2^n second delays is standard. After max retries, state = `failed` and dead-letter for operator review. |
| Suppression logging (not just alert logging) | Behavioral invariant #20: the system must log *why* an alert was not surfaced, not only when one was. Off-hours blocks, OR-window blocks, dedup blocks must all write suppression records. | MEDIUM | Suppression events are first-class rows — same table or linked table to alert_events. Critical for shadow-run diffing. |
| Full decision path reconstructability | Behavioral invariant #19: given any bar timestamp, an operator must be able to reconstruct: bar received → session state → ORB reviewed → CRT reviewed → routing outcome → alert fired or suppressed → delivery result. | HIGH | Requires persisting bar payload, session snapshot, strategy outputs, routing decision, and alert lifecycle as linked rows. This is the audit spine of the whole system. |
| PostgreSQL persistence (replaces JSONL) | JSONL is append-only flat text. You cannot query "all ORB alerts fired on a Tuesday after 09:00 CT" without parsing files. Structured DB is the minimum for a production-grade system. | MEDIUM | Schema must include migrations from day one. Alembic is the standard tool for this in Python. |
| Environment separation (.env-based, no hardcoded secrets) | Hardcoded credentials in a trading system is a security and operational failure. The system must work identically in dev/test/shadow/live with only env-var changes. | LOW | Four named environments: dev, test, shadow, live. All secrets (Telegram token, DB URL, etc.) via .env. Python-dotenv or similar. |
| Health endpoints on every service | Without `/health` (liveness) and `/ready` (readiness) endpoints, you cannot tell if a containerized service has crashed, lost DB connectivity, or is wedged silently. | LOW | Liveness = "process is alive." Readiness = "process can handle work" (DB connected, dependencies up). Both endpoints required per service. |
| CRT provisional label on every CRT alert | Behavioral invariant #17: CRT-P8b must be explicitly labeled provisional on every surfaced alert. Omitting this misrepresents the strategy's certification status to the operator. | LOW | Label must appear in: DB alert row, Telegram message text, and shadow-run output. Not configurable — always present on CRT alerts. |
| No duplicate first-alert per setup | Behavioral invariant #14: once an initial alert fires for a setup, subsequent state transitions for that same setup must not generate a second initial alert. | MEDIUM | Dedup check: query alert_events for `alert_id` with `event_type = 'first_alert'` before generating. If found, suppress and log as `deduped`. |
| Dead-letter / failed delivery visibility | Alerts stuck in `delivery_pending` or `failed` after max retries must be queryable. The operator needs to know if a signal was never delivered. | LOW | Simple DB query: `SELECT * FROM alert_events WHERE state = 'failed'`. Optionally expose via health endpoint count. |

---

### Differentiators (Valuable for This Rebuild; Not Universal Table Stakes)

These features are specifically valuable given this project's constraints and goals. They go beyond what any alert system needs and address the specific risk profile of this controlled behavioral rebuild.

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Shadow-run mode with side-by-side decision comparison | The single largest risk in this rebuild is silent behavioral drift. Shadow mode runs the new system beside the legacy system on the same live feed, capturing both decision sequences, and surfaces any divergence before cutover. This is not a general deployment pattern — it is a safety gate specific to this project. | HIGH | See shadow-run design notes below. This is not optional for this project — it is a cutover prerequisite (behavioral invariant #24). |
| Structured suppression taxonomy | Rather than logging "alert not sent," categorize suppressions: `off_hours`, `or_window`, `crt_not_eligible`, `deduped`, `strategy_disqualified`. Enables targeted queries like "how many times was CRT blocked off-hours this week?" | MEDIUM | Adds a `suppression_reason` enum column to suppression events. Low cost, high audit value. |
| Per-bar routing trace | For every closed bar processed, persist a row recording: which strategies were evaluated, what outcome each returned, and why. This is more granular than just alert events — it covers the bars where nothing fired and explains why. | MEDIUM | This is the record that makes behavioral invariant #11 (router must remain auditable) provable, not just claimed. |
| Delivery attempt log (all retries persisted) | Each Telegram send attempt — successful or not — gets its own row with timestamp, attempt number, HTTP status, and error message if any. | LOW | Separate `delivery_attempts` table linked to alert_events. Enables post-incident analysis of delivery failures without log archaeology. |
| Acceptance test suite (A–F test cases) | Automated tests that verify all 24 behavioral invariants against the new system before shadow-run begins. These are not unit tests — they are scenario tests: "given this bar sequence, assert this routing outcome." | HIGH | Must cover: off-hours suppression, OR-window CRT block, ORB-first evaluation, CRT first-alert timing, no-duplicate-first-alert, Telegram dedupe. |
| Database migration management from day one | Using Alembic (or equivalent) from the first table creation ensures the schema can evolve without manual SQL scripts and supports reproducible environment setup. | LOW | Should be part of the initial service startup: `alembic upgrade head` before the service accepts requests. |

---

### Anti-Features (Deliberately Not Building)

These are features that seem useful but would violate the project's governing constraints, introduce unbounded complexity, or contradict the stated scope.

| Feature | Why Requested | Why Problematic | Alternative |
|---------|---------------|-----------------|-------------|
| Trade execution / order placement | "Why not close the loop?" | Categorically out of scope. Adds regulatory, financial, and operational risk that this system is explicitly not designed to manage. Behavioral invariant #18. | System remains alert-only. Operator acts on alerts manually. |
| Telegram as decision engine | "Let the operator reply to approve/reject an alert" | Telegram delivery is a read-only output channel. Making it bidirectional blurs the boundary between delivery layer and decision engine (behavioral invariant #15). Adds surface area for timing bugs and state corruption. | Decisions belong in the strategy engine only. |
| Strategy blending (ORB + CRT hybrid signals) | "What if both fire on the same bar?" | Behavioral invariant #4. ORB and CRT are governed-separate systems. Blending them creates unvalidated behavior that has never been tested and cannot be compared against the legacy system. | ORB primary, CRT secondary, never merged. |
| FVG in active live routing | "FVG is already implemented as a research baseline" | FVG-P3 is explicitly excluded from the active live flow (behavioral invariant #3). Including it would change the routing behavior the shadow-run is trying to validate. | FVG stays as a documented reserve baseline. No live evaluation. |
| Auto-promote CRT to certified status | "CRT has been running long enough" | Certification status change is a governed decision that requires explicit operator approval, not an automated threshold. Automating it removes human oversight from a risk-bearing decision. | CRT remains provisional. Promotion is a separate future governed project. |
| Alert fan-out to multiple channels | "Also send to Discord / email / webhooks" | Multi-channel delivery multiplies the state machine complexity (each channel needs its own lifecycle, retry, and dedup logic). This system's only delivery target is Telegram. | Telegram-only for this milestone. Multi-channel is a future architectural decision. |
| Real-time dashboard / UI | "I want to see the system status in a browser" | A UI is not in scope. Health endpoints and DB queries cover the observability need for a single-operator system. | Operator queries DB directly; health endpoints expose service status. |
| Strategy parameter tuning via API | "Let me adjust CRT thresholds without redeploying" | Dynamic strategy parameters undermine the "controlled behavioral rebuild" premise. The new system must match the legacy system's behavior exactly, not introduce a new parameter surface. | Parameters locked to current validated values via env config. Changes require a new governed project. |

---

## Feature Dependencies

```
PostgreSQL schema + migrations
    └──required by──> Alert event lifecycle (created/surfaced/etc.)
    └──required by──> Suppression logging
    └──required by──> Per-bar routing trace
    └──required by──> Delivery attempt log

Alert event lifecycle
    └──required by──> Idempotent Telegram delivery (dedup check hits DB)
    └──required by──> Dead-letter visibility
    └──required by──> Shadow-run comparison (both systems write to comparable event streams)

Stable alert_id (per setup)
    └──required by──> No-duplicate-first-alert enforcement
    └──required by──> Idempotent delivery (idempotency key = alert_id)
    └──required by──> Shadow-run diffing (match events by alert_id across systems)

Environment separation (.env)
    └──required by──> Shadow-run mode (shadow env must be isolated from live env)
    └──required by──> Acceptance tests (tests must run against test env, not live)

Health endpoints
    └──enhanced by──> DB connectivity check in readiness probe
    └──enhanced by──> Failed-alert count in health response

Acceptance test suite (A–F)
    └──required by──> Shadow-run gate (tests must pass before shadow-run begins)
    └──required by──> Cutover gate (shadow parity + A–F pass = cutover authorized)

Shadow-run mode
    └──required by──> Cutover authorization (behavioral invariant #24)
    └──requires──> Alert event lifecycle (to compare events side-by-side)
    └──requires──> Per-bar routing trace (to diff routing decisions, not just alert outcomes)
    └──requires──> Suppression logging (divergence in suppression is a behavioral drift signal)
```

### Dependency Notes

- **PostgreSQL schema requires migrations from day one:** Retrofitting Alembic after tables exist is painful. The very first table creation must happen through a migration.
- **Alert event lifecycle requires stable alert_id:** You cannot deduplicate delivery or compare shadow events without a stable, deterministic ID for each setup instance.
- **Shadow-run requires suppression logging:** A shadow-run that only compares alerts-fired will miss the most dangerous divergences — cases where the legacy system suppressed an alert but the new system fired one (or vice versa). Suppression events must be comparable.
- **Acceptance tests conflict with shadow-run timing:** Tests must pass *before* shadow-run starts. Shadow-run is not a substitute for acceptance tests — it is a second gate that only opens after the first gate clears.

---

## Shadow-Run Comparison Design

This section is specific to this project and warrants detailed treatment because it is the cutover gate.

### What shadow-run must prove

Shadow-run is not A/B testing (two versions serving different users). It is behavioral parity validation: the new system processes the same inputs as the legacy system and must produce decisions that match within an acceptable divergence threshold — ideally zero divergence for any governed behavior.

### What shadow-run must capture (both systems)

For each closed bar processed:

1. Bar payload received (timestamp, OHLCV, vwap, major_news)
2. Session state at time of evaluation (in_trade_window, or_building, off_hours)
3. ORB evaluation outcome (state name, eligible/ineligible, reason)
4. CRT evaluation outcome (state name, eligible/ineligible, reason) — or "not evaluated" if gated
5. Routing decision (which strategy surfaced, or suppression reason)
6. Alert generated (alert_id, strategy, direction, entry, stop, target) or suppression record

### What constitutes a divergence

| Divergence Type | Severity | Meaning |
|-----------------|----------|---------|
| Alert fired in new, not in legacy | CRITICAL | New system is generating signals the legacy never would — false alert risk |
| Alert fired in legacy, not in new | CRITICAL | New system is missing signals — behavioral regression |
| Alert fired in both but different direction/entry/stop/target | CRITICAL | Strategy output has drifted |
| CRT eligible in new, not in legacy (or vice versa) | HIGH | Routing boundary is misaligned |
| Suppression reason differs | MEDIUM | Audit labels differ but outcome matches — investigate |
| Delivery timing differs | LOW | Not a behavioral issue, delivery layer difference only |

### Comparison mechanism

The shadow-run comparison is most reliably implemented as a DB query joining the two event streams on `(bar_timestamp, instrument)` and computing diffs. This is preferable to log diffing because:

- Both systems write structured rows to the same schema
- The comparison is queryable, not a line-by-line text diff
- Divergences can be filtered by type, time window, and strategy
- The shadow comparison itself is auditable

### What the comparison tool must output

- A per-bar diff report: for each bar, MATCH or DIVERGE with details
- A summary: total bars processed, match count, divergence count, divergence types
- A parity verdict: PASS (zero critical divergences) or FAIL (any critical divergence)
- The parity verdict is the cutover gate signal

---

## MVP Definition

For this milestone, "MVP" means: the system passes acceptance tests A–F and is ready to enter shadow-run. It does not mean cutover.

### Launch With (Milestone v1 — shadow-run-ready)

- [ ] PostgreSQL schema with migrations — no schema, nothing else works
- [ ] Structured alert event table with all lifecycle states — the audit spine
- [ ] Suppression logging (not just alert logging) — required for shadow comparison
- [ ] Per-bar routing trace — required for shadow divergence analysis
- [ ] Stable alert_id propagated through all layers — required for dedup and comparison
- [ ] Idempotent Telegram delivery with retry and backoff — enables live delivery testing
- [ ] Health endpoints (liveness + readiness) on all services — required for operational confidence
- [ ] Environment separation (.env, dev/test/shadow/live) — required before shadow-run
- [ ] Acceptance test suite A–F passing — required gate before shadow-run

### Add After Validation (Post-shadow, pre-cutover)

- [ ] Shadow-run comparison tool — only useful once both systems are running side by side
- [ ] Parity report generation — follows from comparison tool

### Future Consideration (Post-cutover)

- [ ] Structured suppression taxonomy with queryable enum reasons — useful for analytics, not a safety gate
- [ ] Delivery attempt log (per-retry rows) — operational nicety, not required for correctness

---

## Feature Prioritization Matrix

| Feature | Operator Value | Implementation Cost | Priority |
|---------|---------------|---------------------|----------|
| PostgreSQL schema + migrations | HIGH | LOW | P1 |
| Alert event lifecycle (all states) | HIGH | MEDIUM | P1 |
| Suppression logging | HIGH | MEDIUM | P1 |
| Stable alert_id across layers | HIGH | LOW | P1 |
| Idempotent Telegram delivery + retry | HIGH | MEDIUM | P1 |
| Health endpoints (liveness + readiness) | HIGH | LOW | P1 |
| Environment separation (.env) | HIGH | LOW | P1 |
| Per-bar routing trace | HIGH | MEDIUM | P1 |
| Acceptance tests A–F | HIGH | HIGH | P1 |
| CRT provisional label enforcement | HIGH | LOW | P1 |
| Shadow-run comparison tool | HIGH | HIGH | P2 |
| Parity report / cutover verdict | HIGH | MEDIUM | P2 |
| Suppression taxonomy (enum reasons) | MEDIUM | LOW | P3 |
| Delivery attempt log (per-retry rows) | MEDIUM | LOW | P3 |
| Dead-letter query interface | MEDIUM | LOW | P3 |

**Priority key:**
- P1: Required for shadow-run-ready milestone
- P2: Required for cutover gate
- P3: Post-cutover operational improvement

---

## Sources

- [Idempotency Patterns when Stream Processing Messages (LinkedIn/Medium)](https://medium.com/@connectmadhukar/idempotency-patterns-when-stream-processing-messages-3df44637b6af)
- [At-Least-Once vs. Exactly-Once Webhook Delivery Guarantees (Hookdeck)](https://hookdeck.com/webhooks/guides/webhook-delivery-guarantees)
- [Webhook Deduplication Checklist for Developers (Latenode)](https://latenode.com/blog/webhook-deduplication-checklist-for-developers)
- [Shadow Deployment Strategy Guide (MOSS)](https://moss.sh/deployment/shadow-deployment-strategy-guide/)
- [Shadow Testing for Optimization Models and Decision Algorithms (Nextmv)](https://www.nextmv.io/blog/what-is-shadow-testing-for-optimization-models-and-decision-algorithms)
- [Microsoft Engineering Fundamentals: Shadow Testing](https://microsoft.github.io/code-with-engineering-playbook/automated-testing/shadow-testing/)
- [Production-Ready Audit Logs in PostgreSQL (Medium)](https://medium.com/@sehban.alam/lets-build-production-ready-audit-logs-in-postgresql-7125481713d8)
- [Readiness vs. Liveness Probes: A Python Developer's Guide (Medium)](https://medium.com/@jtc.21.am/readiness-vs-liveness-and-startup-probes-a-python-developers-guide-to-healthy-services-91fff180f258)
- [Error Handling in Distributed Systems (Temporal)](https://temporal.io/blog/error-handling-in-distributed-systems)
- Project source: `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — 24 governing behavioral invariants
- Project source: `gsd_handoff/PDS.md` — product design specification
- Project source: `.planning/PROJECT.md` — requirements and constraints

---
*Feature research for: Containerized governed trading alert delivery system (ORB-CRT 3.0)*
*Researched: 2026-03-24*
