# Phase 4: Session Engine - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Chicago session governance only: classify each ingested bar into the correct session window, persist exactly one `session_snapshot` per processed bar, and record off-hours suppression as audit data. This phase stops before ORB, CRT, routing, surfaced alerts, Telegram delivery, or execution behavior.

In scope:
- `America/Chicago` session clock logic
- OR window classification (`08:30-08:44` CT)
- eligible trade window classification (`08:45-10:29` CT)
- off-hours classification before `08:30` CT and after `10:30` CT
- persistence into `session_snapshots`
- engine-side suppression/audit output for off-hours bars
- session-focused unit and integration tests

Out of scope:
- ORB strategy evaluation
- CRT strategy evaluation
- ORB/CRT sequencing changes
- routing precedence or surfaced-alert semantics
- Telegram behavior
- trade execution

</domain>

<decisions>
## Implementation Decisions

### Locked Decisions

- Session governance runs in `America/Chicago`
- Every processed bar must produce exactly one `session_snapshot`
- OR window and eligible trade window are separate classifications
- Off-hours bars must be suppressed and audited
- This phase must not surface alerts or evaluate ORB/CRT logic

### Assumptions For Planning

- Engine already receives normalized bars from Phase 3 and can be extended with a session-only processing path
- Existing `session_snapshots` schema from Phase 2 is sufficient for the fields needed by Phase 4
- Off-hours suppression can be recorded as persisted audit-friendly data without introducing `routing_outcomes` or `alert_events` yet

### Claude's Discretion

- module layout for session clock helpers inside engine
- whether Phase 4 is split into one or multiple plans
- exact persistence helper boundaries, as long as one snapshot per bar is enforced

</decisions>

<canonical_refs>
## Canonical References

- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md`
- `gsd_handoff/TDS.md`
- `gsd_handoff/PDS.md`
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `.planning/REQUIREMENTS.md`
- `.planning/ROADMAP.md`
- `.planning/phases/03-ingestion-service/03-02-PLAN.md`

</canonical_refs>

<code_context>
## Existing Code Insights

- Phase 3 now forwards accepted bars from ingestor to engine with `raw_bar_id`
- `services/shared/db/models.py` already defines `session_snapshots`
- `services/engine/app/main.py` currently contains only service skeleton behavior plus the ingestion stub used for Phase 3 verification
- No dedicated session-clock module, session repository, or suppression audit helper exists yet

</code_context>

<specifics>
## Specific Ideas

- Split Phase 4 into two plans:
  - Plan `04-01`: pure session clock + window classification + direct unit proof of A1/A2/A3 timing boundaries
  - Plan `04-02`: engine persistence path that writes one `session_snapshot` per processed bar and records off-hours suppression
- Keep ORB/CRT out of the first implementation by returning session-state data only
- Use explicit boundary tests for `08:29`, `08:30`, `08:44`, `08:45`, `10:29`, and `10:30` CT

</specifics>

<deferred>
## Deferred Ideas

- ORB state transitions
- CRT eligibility/routing evaluation
- surfaced alert creation
- Telegram delivery
- replay/shadow comparison features

</deferred>

---

*Phase: 04-session-engine*
*Context gathered: 2026-03-24*
