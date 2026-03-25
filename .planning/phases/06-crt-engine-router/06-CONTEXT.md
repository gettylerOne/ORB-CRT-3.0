# Phase 6: CRT Engine + Router - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Port the governed CRT engine and router behavior into the engine service on top of the verified Phase 5 ORB implementation. Phase 6 must preserve the CRT first-alert timing invariant, add router persistence, and create surfaced alert audit rows without adding Telegram delivery, retries, worker execution, or trade execution.

In scope:
- port CRT logic from `gsd_handoff/legacy/crt_live_detector.py`
- port router behavior from `gsd_handoff/legacy/strategy_router.py`
- preserve first CRT alert timing at `crt_entry_admitted_waiting_progress`
- persist CRT decisions to `strategy_decisions`
- persist routing outcomes to `routing_outcomes`
- persist surfaced alerts to `alert_events`
- prove off-hours and OR-window CRT blocking behavior
- prove eligible-trade-window parallel availability with ORB-first precedence

Out of scope:
- Telegram sending
- delivery retries or worker lifecycle
- trade execution
- shadow-run comparison
- requirements remapping outside Phase 6

</domain>

<decisions>
## Implementation Decisions

### Locked Decisions

- ORB remains primary and must be evaluated first on every closed bar.
- CRT remains the secondary lane and must preserve its current proven first-alert timing.
- ORB and CRT are both available during `eligible_trade_window`.
- CRT does not require same-day ORB disqualification to become eligible in Phase 6.
- ORB and CRT must remain separate governed systems with no blending.
- The first CRT alert must fire at `crt_entry_admitted_waiting_progress` only.
- Later CRT states such as `crt_target_reached_after_alert`, `crt_progress_checkpoint_reached_after_alert`, and `crt_progress_checkpoint_failed` are audit-only for first-alert purposes.
- Telegram remains delivery-only.
- No auto-execution may be introduced.
- Phase 6 must not add Telegram delivery, retries, worker behavior, or trade execution.
- Phase 6 must maintain reconstructable linkage from `market_bars` to `session_snapshots` to `strategy_decisions` to `routing_outcomes` and `alert_events`.

### Planning Constraints

- Final authority for router behavior in Phase 6 is the operator-confirmed parallel model as captured in this Phase 6 planning context and implemented in `gsd_handoff/legacy/strategy_router.py`.
- `gsd_handoff/legacy/strategy_router.py` sets both `orb_eligible` and `crt_eligible` from `eligible_trade_window`; this is treated as source-of-truth behavior to preserve for routing policy.
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`, `CURRENT_PROVEN_BEHAVIOR.md`, `PDS.md`, `TDS.md`, and `ACCEPTANCE_TEST_CASES.md` conflict with the operator-confirmed router policy and should not override it for Phase 6 routing eligibility.
- `.planning/PROJECT.md`, `.planning/ROADMAP.md`, and `.planning/REQUIREMENTS.md` already align with the parallel model.
- Requirements mapped to this phase are `CRT-01` through `CRT-06`, `ROUTE-01` through `ROUTE-06`, and `AUDIT-03`.

### the agent's Discretion

- exact file/module layout under `services/engine/app`
- exact split between CRT-port and router-persistence waves
- exact replay fixtures and smoke harness design, as long as they prove first-alert timing, router gating, and persistence linkage

</decisions>

<canonical_refs>
## Canonical References

- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md`
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `gsd_handoff/PDS.md`
- `gsd_handoff/TDS.md`
- `gsd_handoff/legacy/crt_live_detector.py`
- `gsd_handoff/legacy/strategy_router.py`
- `.planning/PROJECT.md`
- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- `.planning/STATE.md`
- `.planning/phases/05-orb-engine/05-01-SUMMARY.md`
- `.planning/phases/05-orb-engine/05-02-SUMMARY.md`
- `.planning/phases/05-orb-engine/05-03-SUMMARY.md`

</canonical_refs>

<code_context>
## Existing Code Insights

- `services/engine/app/main.py` currently classifies session, evaluates ORB, persists an ORB decision, and exposes ORB state only.
- `services/engine/app/repository.py` currently persists `session_snapshots` and ORB `strategy_decisions`.
- `services/shared/db/models.py` already includes `routing_outcomes` and `alert_events`, so Phase 6 can use the existing schema.
- `gsd_handoff/legacy/crt_live_detector.py` contains the canonical CRT state machine and confirms the first actionable alert is emitted at `crt_entry_admitted_waiting_progress`.
- `gsd_handoff/legacy/strategy_router.py` currently implements parallel eligibility during `eligible_trade_window`, and that behavior is the governing Phase 6 router policy.

</code_context>

<specifics>
## Specific Ideas

- Make the first execution wave lock the router authority and encode a contract test that preserves parallel eligibility during `eligible_trade_window`.
- Keep CRT as a pure evaluator before router/persistence wiring, mirroring the safer Phase 5 split.
- Encode explicit negative tests for non-actionable CRT phases and duplicate-alert prevention before integrated ingest wiring.
- Treat surfaced `alert_events` in Phase 6 as audit rows only; delivery remains a Phase 7 concern.

</specifics>

<deferred>
## Deferred Ideas

- Telegram send formatting and dispatch
- delivery retry and idempotent resend protection
- worker polling or background execution
- shadow comparator and cutover verdicts

</deferred>

---

*Phase: 06-crt-engine-router*
*Context gathered: 2026-03-24*
