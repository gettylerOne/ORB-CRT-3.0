# Phase 7: Alerter + Worker + Delivery Lifecycle - Research

**Researched:** 2026-03-24
**Domain:** Telegram delivery enablement on top of the verified engine/router audit trail
**Confidence:** MEDIUM

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- Telegram is delivery-only and must never decide whether an alert exists.
- No auto-execution may be introduced.
- CRT alerts must remain labeled provisional in every delivered message.
- Phase 7 must operate only on already-surfaced alert records from Phase 6.
- ORB/CRT strategy and routing behavior must remain unchanged from Phase 6.
- Delivery lifecycle must be reconstructable through `alert_event -> alert_delivery_attempts`.
- Delivery dedupe must survive restarts and retries.
- `ALERT-02` will be satisfied by a DB-level unique constraint on `alert_events.dedupe_key`, added in Phase 7 if not already present.

### Planning Constraints

- `services/alerter/app/main.py` is still a health-check skeleton; no receive/send path exists yet.
- `services/worker/app/main.py` is still a health-check skeleton; no DB-backed polling or retry loop exists yet.
- `ALERT-01` requires engine→alerter internal HTTP delivery initiation; Phase 6 currently persists `alert_events` but does not forward them anywhere.
- `ALERT-02` requires DB-level dedupe on a stable `dedupe_key`, but the current schema only has a UNIQUE constraint on `(setup_id, alert_type, strategy)`.
- The plan resolves that gap by adding explicit schema/model work in Wave 1 for a unique `dedupe_key` guarantee.
- Requirements mapped to this phase are `ALERT-01` through `ALERT-06`, `AUDIT-04`, and `AUDIT-05`.

### Deferred Ideas (OUT OF SCOPE)

- strategy changes
- routing changes
- shadow-run work
- broker/execution behavior
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| ALERT-01 | Engine forwards surfaced alerts to alerter via internal HTTP, alerter formats and sends Telegram | Add explicit engine→alerter HTTP contract and keep message-formatting isolated in alerter |
| ALERT-02 | Stable dedupe key and DB-level dedupe survive restarts | Add explicit schema/model work for a unique `dedupe_key`, then prove retries/restarts reuse it |
| ALERT-03 | Exponential-backoff retry for transient Telegram failures | Keep retry policy configurable and prove transient vs permanent handling separately |
| ALERT-04 | Worker polls failed/pending records and retries within window | Split worker polling/retry into its own wave after direct alerter path is proven |
| ALERT-05 | CRT Telegram messages always labeled provisional | Encode formatter tests for CRT-specific labeling |
| ALERT-06 | Every delivered alert message includes required payload fields | Build formatter contract directly from acceptance D1/D2 |
| AUDIT-04 | Persist delivery attempts with provider response and timestamps | Reuse existing `alert_delivery_attempts` table with explicit repository helpers |
| AUDIT-05 | Maintain full FK chain through delivery attempts | Add stack-level queries that walk the full chain back to `market_bars` |
</phase_requirements>

## Summary

Phase 7 is not mostly about Telegram HTTP calls. The real risk is lifecycle integrity: once delivery starts, the system must be able to prove what was attempted, what succeeded, what failed, and what was retried without changing any upstream alerting behavior. That means the delivery contract, dedupe behavior, and retry state transitions should be planned before any provider-specific send code.

The current codebase already has the right persistence primitives but not the right service wiring. `alert_events` and `alert_delivery_attempts` exist in schema, yet the engine does not forward surfaced alerts to the alerter, and both alerter and worker are skeletons. The safest execution order is therefore: first lock the delivery contract and dedupe approach, then implement direct alerter send + persistence, then add worker retry behavior, then prove the whole lifecycle in stack smoke tests.

The schema read surfaced one likely execution risk: `ALERT-02` expects dedupe to be DB-enforced on a stable `dedupe_key`, while the current database only enforces uniqueness on `(setup_id, alert_type, strategy)`. If that remains unresolved, Phase 7 could "pass" happy-path tests while still leaving duplicate delivery exposed after restart or replay. The plan therefore chooses the explicit fix: add a schema/model change for unique `dedupe_key` in Wave 1 and build the rest of delivery on top of that guarantee.

**Primary recommendation:** Split Phase 7 into four waves: contract + dedupe decision, alerter send path, worker retry path, and full stack delivery lifecycle proof.

## Architecture Patterns

### Pattern 1: Alerter formats and sends, worker retries

Keep the alerter responsible for initial delivery attempts and message formatting. Keep the worker responsible for polling pending/failed deliveries and retrying them within policy limits.

### Pattern 2: Delivery lifecycle is persistence-first

Each send attempt should create or update persisted state before the next retry decision is made. This keeps delivery auditable across process restarts.

### Pattern 3: Formatter contract is strategy-agnostic except CRT labeling

Most message fields should come from the surfaced alert contract without strategy-specific branching. CRT should add provisional labeling and nothing more.

### Pattern 4: Retry semantics must distinguish transient from terminal failure

Transient provider failures should schedule retries with backoff. Permanent validation/auth failures should mark terminal failure and stop retrying.

## Common Pitfalls

### Pitfall 1: Treating Telegram send success as the source of truth

Delivery should reflect surfaced alerts, not create them. Telegram outcomes belong in persistence, not in routing or engine logic.

### Pitfall 2: Building retry logic before direct send is proven

That makes it much harder to tell whether failures come from send formatting, DB state transitions, or worker scheduling.

### Pitfall 3: Assuming current schema already satisfies `ALERT-02`

The model has a `dedupe_key` column, but the current UNIQUE constraint is elsewhere. That gap needs an explicit plan.

### Pitfall 4: Forgetting the full FK chain in smoke proof

Phase 7 is not verified unless a delivery attempt can be traced back through `alert_event`, `routing_outcome`, `strategy_decision`, `session_snapshot`, and `market_bar`.

## Key Insight

Phase 7 should prove lifecycle correctness, not just "message sent". Delivery becomes trustworthy only when send, failure, retry, and dedupe are all reconstructable in PostgreSQL.
