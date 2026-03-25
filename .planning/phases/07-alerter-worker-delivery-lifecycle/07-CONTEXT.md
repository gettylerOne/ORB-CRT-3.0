# Phase 7: Alerter + Worker + Delivery Lifecycle - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Enable Telegram delivery for already-surfaced alerts, persist delivery attempts and outcomes, and wire the worker retry loop without changing strategy or routing behavior proven in Phases 4-6.

In scope:
- alerter HTTP contract from engine to alerter
- Telegram message formatting and send path
- persisted delivery attempts in `alert_delivery_attempts`
- retry/backoff policy for transient delivery failures
- worker polling and retry execution for failed/pending deliveries
- proof that CRT messages remain labeled provisional
- proof that Telegram remains delivery-only

Out of scope:
- strategy evaluation changes
- routing eligibility changes
- auto-execution or broker integration
- shadow-run comparison
- acceptance-suite aggregation beyond Phase 7 delivery cases

</domain>

<decisions>
## Implementation Decisions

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
- Phase 7 will close that gap with an explicit schema/model migration adding a unique constraint or unique index on `alert_events.dedupe_key`, plus persistence proof that retries/restarts reuse the same key.
- Phase 6 already persists surfaced `alert_events`, so Phase 7 must build on that audit foundation rather than recreate surfacing logic.
- Requirements mapped to this phase are `ALERT-01` through `ALERT-06`, `AUDIT-04`, and `AUDIT-05`.

### the agent's Discretion

- exact split between alerter and worker execution waves
- exact API shape for engine→alerter HTTP, as long as it carries the governed surfaced-alert contract
- exact retry timings, provided they are explicit, configurable, and testable

</decisions>

<canonical_refs>
## Canonical References

- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md`
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `.planning/PROJECT.md`
- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- `.planning/STATE.md`
- `.planning/phases/06-crt-engine-router/06-01-SUMMARY.md`
- `.planning/phases/06-crt-engine-router/06-02-SUMMARY.md`
- `.planning/phases/06-crt-engine-router/06-03-SUMMARY.md`
- `.planning/phases/06-crt-engine-router/06-04-SUMMARY.md`

</canonical_refs>

<code_context>
## Existing Code Insights

- `services/engine/app/main.py` now persists surfaced `alert_events` but does not forward them to the alerter service.
- `services/shared/db/models.py` already contains `alert_events` and `alert_delivery_attempts`.
- `services/alerter/app/main.py` currently exposes only `/health` and `/ready`.
- `services/worker/app/main.py` currently exposes only `/health` and `/ready`.
- `.env.example` currently exposes `ENGINE_BASE_URL` but no alerter URL, Telegram credentials, retry config, or worker polling config.

</code_context>

<specifics>
## Specific Ideas

- Make the first wave resolve the delivery dedupe contract and config surface before send/retry code begins.
- Put the dedupe schema fix in Wave 1 so later delivery and retry work builds on the actual DB guarantee required by `ALERT-02`.
- Keep alerter send logic separate from worker retry logic so the initial delivery path can be proven before background retry behavior is layered on.
- Use smoke verification to prove both direct delivery and retry recovery through PostgreSQL-backed state, not just mocked HTTP calls.
- Treat Phase 7 as delivery-lifecycle work only; no new alert surfacing rules should be added here.

</specifics>

<deferred>
## Deferred Ideas

- shadow alerter behavior
- parity comparison of delivery outcomes
- production cutover operations

</deferred>

---

*Phase: 07-alerter-worker-delivery-lifecycle*
*Context gathered: 2026-03-24*
