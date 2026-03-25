# Phase 12: Shadow Replay Evidence and Milestone Closure - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning
**Source:** narrowed milestone audit after Phase 11 completion

<domain>
## Phase Boundary

Phase 12 is the final archival-readiness phase.

This phase is limited to:
- producing a fresh representative shadow replay against the current rebuilt stack
- persisting fresh `shadow_comparisons` evidence for that replay
- recording a concrete `PARITY VERDICT: PASS`
- updating milestone artifacts and re-auditing after that proof lands

This phase does **not** include:
- redesigning runtime behavior
- reopening Phase 11 traceability work
- changing governance
- introducing new strategy logic
</domain>

<decisions>
## Locked Decisions

### Scope
- Use `.planning/v1.0-MILESTONE-AUDIT.md` as the source of truth for the remaining blocker.
- Treat Phase 8 tooling as already built and accepted; Phase 12 is about fresh proof, not reimplementation.
- Keep the work narrow: replay, verdict, artifact reconciliation, re-audit.

### Governance
- Preserve governance unchanged:
- ORB-first
- CRT-secondary
- CRT only after governed ORB disqualification
- no blending
- Telegram delivery-only
- no auto-execution
- first CRT alert at `crt_entry_admitted_waiting_progress`

### Evidence policy
- The replay proof must be tied to the current stack, not only the old Phase 8 acceptance artifacts.
- If replay or verdict does not pass, record that honestly instead of forcing milestone closure.
</decisions>

<canonical_refs>
## Canonical References

### Milestone closure state
- `.planning/v1.0-MILESTONE-AUDIT.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/REQUIREMENTS.md`

### Existing shadow infrastructure
- `.planning/phases/08-shadow-run-acceptance-gate/08-01-SUMMARY.md`
- `.planning/phases/08-shadow-run-acceptance-gate/08-02-SUMMARY.md`
- `.planning/phases/08-shadow-run-acceptance-gate/08-03-SUMMARY.md`
- `.planning/phases/08-shadow-run-acceptance-gate/08-UAT.md`
- `docker-compose.shadow.yml`
- `scripts/replay_shadow.py`
- `scripts/parity_verdict.py`
- `services/engine/app/shadow_comparator.py`

### Current live-proof state to tie against
- `.planning/phases/10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure/10-VERIFICATION.md`
- `.planning/phases/11-milestone-verification-and-traceability-backfill/11-VERIFICATION.md`
</canonical_refs>

<specifics>
## Specific Ideas

- Plan the replay/proof step separately from the documentation/re-audit step so execution can stop cleanly if parity fails.
- Require persisted `shadow_comparisons` queries and a captured verdict output, not just a narrative claim.
- Use a human checkpoint around the live replay and verdict commands.
</specifics>

<deferred>
## Deferred Ideas

- None inside v1 once Phase 12 is complete
</deferred>

---

*Phase: 12-shadow-replay-evidence-and-milestone-closure*
*Context gathered: 2026-03-25 from narrowed milestone audit*
