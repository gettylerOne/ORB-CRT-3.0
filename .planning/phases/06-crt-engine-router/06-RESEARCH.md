# Phase 6: CRT Engine + Router - Research

**Researched:** 2026-03-24
**Domain:** Faithful CRT/router port into the existing FastAPI/SQLAlchemy engine service
**Confidence:** MEDIUM

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- ORB remains primary and must be evaluated first on every closed bar.
- CRT remains the secondary lane and must preserve its current proven first-alert timing.
- ORB and CRT are both available during `eligible_trade_window`.
- CRT does not require same-day ORB disqualification to become eligible in Phase 6.
- ORB and CRT must remain separate governed systems with no blending.
- The first CRT alert must fire at `crt_entry_admitted_waiting_progress` only.
- Later CRT states are audit-only for first-alert purposes.
- Telegram remains delivery-only.
- No auto-execution may be introduced.
- Phase 6 must not add Telegram delivery, retries, worker behavior, or trade execution.
- Phase 6 must maintain reconstructable linkage from `market_bars` to `session_snapshots` to `strategy_decisions` to `routing_outcomes` and `alert_events`.

### Planning Constraints

- Final authority for router behavior in Phase 6 is the operator-confirmed parallel model as captured in `06-CONTEXT.md` and implemented in `gsd_handoff/legacy/strategy_router.py`.
- `gsd_handoff/legacy/strategy_router.py` implements parallel CRT eligibility during `eligible_trade_window`; this is treated as source-of-truth behavior to preserve for routing policy.
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`, `CURRENT_PROVEN_BEHAVIOR.md`, `PDS.md`, `TDS.md`, and `ACCEPTANCE_TEST_CASES.md` conflict with the operator-confirmed router policy and do not override it for Phase 6 routing eligibility.
- `.planning/PROJECT.md`, `.planning/ROADMAP.md`, and `.planning/REQUIREMENTS.md` already align with the parallel model.
- Requirements mapped to this phase are `CRT-01` through `CRT-06`, `ROUTE-01` through `ROUTE-06`, and `AUDIT-03`.

### Deferred Ideas (OUT OF SCOPE)

- Telegram delivery
- worker/retry behavior
- trade execution
- shadow-run comparison
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| CRT-01 | CRT engine ported from `crt_live_detector.py` `CRTLiveDetector.on_bar()` into engine service | Port the legacy state machine as a governed unit before any router wiring |
| CRT-02 | First CRT alert fires at `crt_entry_admitted_waiting_progress` only | Encode positive and negative tests around entry-admission versus later states |
| CRT-03 | Intermediate CRT states produce no surfaced alert | Keep CRT evaluator outputs and router surfacing separate so non-actionable states stay silent |
| CRT-04 | Later CRT states are audit-only and do not generate a second initial alert | Replay post-alert progress/target paths and assert no second surfaced first-alert |
| CRT-05 | Duplicate first-alert suppression is preserved | Verify legacy `alert_id` dedup behavior directly from the ported evaluator |
| CRT-06 | CRT decision persisted to `strategy_decisions` | Reuse the Phase 5 persistence contract for CRT rows |
| ROUTE-01..06 | Router behavior and persistence | Preserve the operator-confirmed parallel router policy with explicit persistence and precedence proof |
| AUDIT-03 | `alert_events` stores every surfaced alert | Treat Phase 6 surfaced alerts as persisted audit rows only; Phase 7 will deliver them |
</phase_requirements>

## Summary

Phase 6 has two different kinds of risk, and they should not be solved in the same step. The first is mechanical: porting the CRT state machine faithfully from `crt_live_detector.py` and preserving the first-alert timing and dedup rules. The second is authority clarity: the handoff invariant documents disagree with the operator-confirmed router source about when CRT may become eligible. If those are mixed together, the implementation can look correct while still drifting from the intended router policy.

The CRT source is much less ambiguous than the router source. `gsd_handoff/legacy/crt_live_detector.py` explicitly emits the first fired event at `crt_entry_admitted_waiting_progress`, marks later target/progress states as non-fired, and suppresses duplicate initial alerts through `alert_id` tracking. That makes a pure CRT-port wave low-risk as long as unit parity is established before persistence and routing are added.

The router should be handled as an explicit authority decision. The legacy source currently evaluates both ORB and CRT during `eligible_trade_window`, and the operator has confirmed that parallel model is authoritative for Phase 6. Because the surrounding handoff docs conflict with that policy, the plan should freeze the authority in the planning artifacts and require tests that fail if parallel eligibility disappears or precedence behavior drifts.

**Primary recommendation:** Split Phase 6 into four waves: authority gate, pure CRT evaluator parity, router plus persistence plus surfaced alert audit rows, then full stack replay proof.

## Architecture Patterns

### Pattern 1: Pure CRT evaluator before routing

Port `CRTLiveDetector` into a dedicated engine module that owns only CRT state progression. Do not let router or persistence concerns alter evaluator outputs.

### Pattern 2: Router as a separate policy layer with explicit parallel eligibility

The router should consume ORB and CRT decision objects plus session context, not recreate strategy rules. It must preserve parallel eligibility during `eligible_trade_window` while maintaining ORB-first precedence, which keeps the policy visible and testable.

### Pattern 3: Surfaced alert rows are audit output, not delivery

`alert_events` can be created in Phase 6 as persisted surfaced alerts without sending anything. This satisfies `AUDIT-03` while preserving Telegram delivery-only behavior for Phase 7.

### Pattern 4: Replay-first verification for first-alert timing

Use replay/unit sequences to prove:
- non-actionable CRT phases do not surface alerts
- `crt_entry_admitted_waiting_progress` does surface the first alert
- later states remain audit-only
- duplicate initial alerts are suppressed

## Common Pitfalls

### Pitfall 1: Letting conflicting handoff docs override the operator-confirmed router policy

The docs conflict with the confirmed Phase 6 router source. Silent reversion to disqualification-gated routing would be a behavior change, not a cleanup.

### Pitfall 2: Letting router code decide CRT timing

The timing invariant belongs to the CRT evaluator. If surfacing logic re-derives it later, the initial alert can drift.

### Pitfall 3: Creating `alert_events` only for delivered messages

That would push `AUDIT-03` into Phase 7 and blur the boundary between surfacing and delivery.

### Pitfall 4: Losing suppressed router states

Off-hours and OR-window CRT blocking must remain visible in persisted `routing_outcomes`, not just in unit tests.

## Key Insight

Phase 6 should certify CRT timing first and then preserve the operator-confirmed parallel router policy with explicit tests. The CRT state machine has a clear canonical source, and the router authority must stay explicit because other handoff documents disagree with it.
