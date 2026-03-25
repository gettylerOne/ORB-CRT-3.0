# Phase 5: ORB Engine - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Port the governed ORB engine into the engine service without behavioral drift, using the Phase 4 session engine as the only upstream dependency. Phase 5 must add ORB-only evaluation and persistence, prove OR-building and OR-disqualification behavior, and stop before CRT implementation, routing outcomes, surfaced alerts, Telegram delivery, or trade execution.

In scope:
- port ORB logic from the proven legacy source into `services/engine`
- preserve ORB phase behavior for the governed session lifecycle
- persist ORB decisions into `strategy_decisions`
- prove OR-building and OR-disqualification behavior with unit and stack-level verification
- keep CRT blocked and unimplemented in this phase

Out of scope:
- CRT strategy implementation
- ORB/CRT router behavior beyond preserving Phase 4 session-only boundaries
- surfaced alert creation
- Telegram delivery
- worker/retry behavior
- shadow-run comparison

</domain>

<decisions>
## Implementation Decisions

### Locked Decisions

- ORB remains the certified canonical benchmark and must be evaluated as the primary strategy.
- Phase 5 must preserve governed ORB behavior with zero silent drift from the proven runtime.
- Closed bars only; no incomplete-bar decision path is allowed.
- Chicago session handling from Phase 4 is the governing time context.
- OR window behavior must be preserved: `08:30-08:44` CT is OR-building time.
- ORB disqualification behavior must be preserved, including same-day `or_width_invalid` handling.
- ORB and CRT must remain separate governed systems with no blending.
- Phase 5 must not introduce CRT logic, routing outcomes, surfaced alerts, Telegram delivery, or trade execution.
- ORB decisions must persist to `strategy_decisions` with foreign keys to `session_snapshot` and `market_bar`.

### Planning Constraints

- The legacy `orb_bot.py` source is not present in this workspace at planning time.
- The plan must treat receipt of the operator-supplied ORB source as a prerequisite or explicit read-first dependency for any faithful port work.
- Requirements mapped to this phase are `ORB-01` through `ORB-06`, and acceptance focus is `B1-B2`.
- Phase 4 has already proven session classification and per-bar `session_snapshot` persistence.

### the agent's Discretion

- exact internal module layout for ORB port code under `services/engine/app`
- whether Phase 5 is split into one or multiple execution plans
- exact replay/test harness design, as long as it proves governed ORB states without introducing CRT behavior

</decisions>

<canonical_refs>
## Canonical References

- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md`
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `gsd_handoff/PDS.md`
- `gsd_handoff/TDS.md`
- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- `.planning/STATE.md`
- `.planning/phases/04-session-engine/04-UAT.md`
- `.planning/phases/04-session-engine/04-01-PLAN.md`
- `.planning/phases/04-session-engine/04-02-PLAN.md`

</canonical_refs>

<code_context>
## Existing Code Insights

- `services/engine/app/main.py` currently performs session classification and snapshot persistence only.
- `services/engine/app/session_clock.py` already enforces Chicago session windows and off-hours suppression.
- `services/shared/db/models.py` already includes `strategy_decisions`, so Phase 5 can persist ORB reviews without new schema work if the existing contract is sufficient.
- No ORB engine module, ORB repository helper, ORB decision schema, or ORB verification tests exist yet in the current workspace.
- No local `orb_bot.py` file was found in the repo, so direct source-port planning must account for that dependency.

</code_context>

<specifics>
## Specific Ideas

- Keep Phase 5 ORB-only: persist one ORB `strategy_decision` per processed eligible bar, but do not add router or alert surfacing yet.
- Treat off-hours and OR-window behavior as carried by session state, while Phase 5 focuses on ORB state transitions after session classification.
- Verify at least these governed ORB outcomes:
  - `building_or`
  - `or_not_ready`
  - `or_width_invalid`
  - one long-watch or short-watch retest state
- Encode B1 and B2 explicitly so later CRT/routing work cannot reinterpret generic ORB inactivity as CRT eligibility.

</specifics>

<deferred>
## Deferred Ideas

- CRT engine implementation and first-alert timing invariants
- router eligibility and precedence persistence
- surfaced alert generation and delivery lifecycle
- shadow parity and cutover logic

</deferred>

---

*Phase: 05-orb-engine*
*Context gathered: 2026-03-24*
