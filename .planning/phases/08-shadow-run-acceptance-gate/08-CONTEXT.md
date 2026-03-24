# Phase 8: Shadow-Run + Acceptance Gate - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Run the new engine service beside the legacy bot on identical bar inputs (via DB-backed replay), compare per-bar routing outcomes using a narrow behavior-focused comparator, execute the full A–F acceptance test suite deterministically from fixtures or DB-backed replay, and gate cutover on a parity verdict of PASS at zero critical divergences.

In scope:
- `docker-compose.shadow.yml` override that runs a shadow engine + shadow alerter alongside the production stack
- shadow alerter must NOT send Telegram messages (governed requirement — not up for discussion)
- DB-backed replay as primary input mechanism for both legacy and new engine
- per-bar shadow comparison table or structured log (MATCH / DIVERGE per bar)
- narrow behavior-focused comparator covering the governed field set
- automated A–F acceptance test suite as pytest tests (replay-based, deterministic)
- parity verdict script that outputs PASS / FAIL based on critical divergence rules

Out of scope:
- dual-post live webhook plumbing (unless replay cannot prove parity cleanly)
- strategy evaluation changes
- routing eligibility changes
- Telegram delivery changes
- production cutover operations (cutover is operator-executed after PASS verdict)

</domain>

<decisions>
## Implementation Decisions

### Shadow input mechanism

- DB-backed replay is the primary mechanism — both legacy and new engine are fed from the same stored bar source so inputs are provably identical
- Do not introduce dual-post live webhook plumbing unless replay is insufficient to prove parity
- Replay source is the `market_bars` table (already populated by the production ingestor path)

### Comparator comparison set

Comparison is narrow and behavior-focused. Per-bar, the comparator records:
- `strategy_selected` — which strategy was the active lane
- `orb_allowed` vs `orb_disqualified` — ORB eligibility outcome
- `crt_blocked` vs `crt_admitted` — CRT eligibility outcome
- `routing_outcome` — the final routed decision (surface / suppress / ineligible)
- `suppression_reason` — why no alert surfaced (off-hours, OR-window, trigger-not-ready, etc.)
- `alert_emission_decision` — whether an alert was surfaced (boolean + strategy)
- `first_crt_alert_timing` — specifically whether the first CRT alert appears at `crt_entry_admitted_waiting_progress` and not at any retrospective state

These fields represent behavioral correctness. Non-behavioral fields (internal IDs, metadata ordering, formatting differences, non-semantic timestamps) are informational and do not contribute to the comparator verdict.

### Acceptance test execution model

- A–F test suite must run deterministically from fixtures or DB-backed replay
- Live stack is not required for A–F tests to pass — "pass" means parity on known identical inputs
- Tests must be automated pytest tests (not manual verification steps)
- Each test maps to a named scenario (A1, A2, B1, B2, C1–C5, D1–D3, E1–E3, F1–F5) from `gsd_handoff/ACCEPTANCE_TEST_CASES.md`

### Parity verdict design

**PASS** = zero critical divergences across a representative session replay.

**Critical divergences** (any one of these blocks cutover):
- ORB-first / CRT-secondary behavior broken (ORB not evaluated first, or CRT evaluated as primary)
- Parallel ORB/CRT eligibility violated or strategies blended
- Governed ORB disqualification gating changed (wrong ORB phase triggering/blocking CRT)
- Alert fire/suppress decision changed (an alert surfaced when it should not, or was suppressed when it should fire)
- First CRT alert timing changed (fired at any state other than `crt_entry_admitted_waiting_progress`)

**Non-critical divergences** (logged, not blocking):
- Formatting differences in message payloads
- Metadata ordering differences
- Internal ID differences
- Non-semantic timestamp differences (same session-day, microsecond variance)

**Parity script output:**
- `PASS` — zero critical divergences, cutover unblocked
- `FAIL` — one or more critical divergences found, with structured report of which bars diverged and why

### Locked constraints (carried from prior phases)

- Shadow alerter must NOT send Telegram messages — enforced at service level (ENV or config flag, not trust)
- ORB-first, CRT-secondary, no blending — unchanged
- CRT first alert only at `crt_entry_admitted_waiting_progress` — unchanged
- Parallel evaluation model during `eligible_trade_window` — operator-confirmed; legacy `strategy_router.py` is the comparator target, not the stricter BEHAVIORAL_INVARIANTS.md model where this conflicts

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Acceptance criteria and behavioral invariants
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md` — All A–F test cases; each acceptance test must map to a named case here
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — Governing invariants (note: routing model conflict — legacy strategy_router.py governs over invariant #10 per operator confirmation)
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md` — Proven legacy behavior baseline for comparator

### Legacy source (comparator reference)
- `gsd_handoff/legacy/strategy_router.py` — Canonical routing behavior; parallel eligibility during `eligible_trade_window` is the governing policy
- `gsd_handoff/legacy/crt_live_detector.py` — Canonical CRT state machine; first alert at `crt_entry_admitted_waiting_progress`

### Project governance
- `.planning/PROJECT.md` — Core constraints and governing decisions
- `.planning/ROADMAP.md` — Phase 8 success criteria
- `.planning/REQUIREMENTS.md` — SHADOW-01 through SHADOW-04

### Prior phase summaries (existing implementation to compare against)
- `.planning/phases/07-alerter-worker-delivery-lifecycle/07-CONTEXT.md` — What delivery lifecycle was built
- `.planning/phases/06-crt-engine-router/06-CONTEXT.md` — Router authority and CRT port decisions

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable assets
- `services/engine/app/router.py` — Production router; shadow engine runs this same code path
- `services/engine/app/crt_engine.py` — Production CRT evaluator; shadow replays against this
- `services/engine/app/orb_engine.py` — Production ORB evaluator
- `services/engine/app/repository.py` — Persistence layer; shadow comparator writes to a separate shadow comparison table
- `services/shared/db/models.py` — Existing schema; shadow comparison table is additive

### Established patterns
- Docker Compose override files: `docker-compose.yml` is already the base; shadow adds `docker-compose.shadow.yml` as an override layer
- Service isolation: each service has its own Dockerfile and config; shadow engine/alerter inherit the same images with different ENV
- Replay input: `market_bars` table is already populated by ingestor; replay queries this table

### Integration points
- Shadow engine reads from `market_bars` (same as production) via replay endpoint or direct DB query
- Shadow comparison records written to new `shadow_comparisons` table (additive migration)
- Parity verdict script queries `shadow_comparisons` and outputs structured PASS/FAIL

</code_context>

<specifics>
## Specific Ideas

- The comparator is the critical deliverable — it must record MATCH/DIVERGE per bar with enough detail to explain why a divergence is critical or not
- Keep the A–F test fixture set representative but minimal — enough to cover every governed behavioral boundary (off-hours, OR-window, ORB-disqualification, CRT-entry-timing, delivery lifecycle)
- The parity script should be a standalone runnable CLI command, not embedded in pytest — operators run it to get a verdict before cutover
- Shadow alerter isolation should be enforced by ENV flag (`SHADOW_MODE=true` or `TELEGRAM_DISABLED=true`), not by trust or omission

</specifics>

<deferred>
## Deferred Ideas

- Dual-post live webhook plumbing — only if DB-backed replay proves insufficient
- Prometheus metrics or structured metrics endpoint — v2 requirement (OBS-04), out of scope for Phase 8
- Morning-test snapshot endpoint — v2 (OBS-02), deferred

</deferred>

---

*Phase: 08-shadow-run-acceptance-gate*
*Context gathered: 2026-03-24*
