# Phase 4: Session Engine - Research

**Researched:** 2026-03-24
**Domain:** Chicago session clock, session-window classification, session snapshot persistence, off-hours suppression audit
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| SESSION-01 | Session clock operates in `America/Chicago`; day reset occurs on new session-day boundary | Existing infrastructure already pins container timezone; application logic should use explicit Chicago-zone conversion |
| SESSION-02 | OR window (`08:30-08:45` CT) correctly identified; ORB building phase allowed, CRT blocked | Phase 4 can prove only the window classification and gating flags without implementing strategy behavior |
| SESSION-03 | Eligible trade window (`08:45-10:30` CT) correctly identified | Boundary-based classification can be unit tested before strategy engines exist |
| SESSION-04 | Pre-session and post-session correctly identified; no alerts may surface | Off-hours suppression record can be produced without adding alert logic |
| SESSION-05 | Session snapshot persisted for every processed bar | Phase 2 schema already provides `session_snapshots` |
| AUDIT-01 | Audit chain begins `market_bar -> session_snapshot` | Persisted snapshot linked to `market_bar` is the first audit hop |
| AUDIT-02 | Suppression paths persisted | Off-hours suppression reason can be stored as first-class session/audit data |

</phase_requirements>

---

## Summary

Phase 4 should stay narrow and infrastructure-like even though it lives in the engine service. The first slice should create a pure session-classification module that turns a bar timestamp into Chicago-local session metadata and proves the window boundaries exactly. The second slice should wire that classification into the engine receive path, persist exactly one `session_snapshot` per processed bar, and mark off-hours bars as suppressed in an audit-friendly way.

This preserves the governed build order: session before ORB, ORB before CRT, routing before delivery. It also avoids a subtle failure mode where strategy work begins before the session clock is proven, which would blur the source of any later alert divergence.

---

## Recommended Plan Split

### Plan 04-01

- add session clock / classification helper(s)
- convert incoming timestamps to `America/Chicago`
- prove OR window, eligible trade window, and off-hours boundaries
- cover acceptance-style timing cases A1-A3 at the unit level
- no persistence yet
- no ORB/CRT evaluation yet

### Plan 04-02

- persist `session_snapshots` from engine processing
- enforce exactly one snapshot per processed bar
- record off-hours suppression reason for audit purposes
- add engine-side tests proving snapshot creation and suppression behavior
- keep routing, alerts, and Telegram out of scope

---

## Risks To Avoid

- relying on container-local naive datetimes instead of explicit Chicago-zone conversion
- accidentally encoding ORB or CRT business logic into session classification
- allowing zero or multiple `session_snapshot` rows for the same processed bar
- treating off-hours suppression as an implicit absence rather than persisted audit data
- changing the operator-governed ORB-first / CRT-secondary model during session work

---

## Validation Targets

- a bar at `08:30` CT is OR-window true and trade-window false
- a bar at `08:45` CT is OR-window false and trade-window true
- a bar before `08:30` CT or at/after `10:30` CT is off-hours with both windows false
- each processed bar creates exactly one `session_snapshot`
- off-hours bars create an auditable suppression record without surfacing alerts

---

## Sources

- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md`
- `gsd_handoff/TDS.md`
- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- `.planning/research/PITFALLS.md`
- `.planning/research/SUMMARY.md`

---

*Phase: 04-session-engine*
*Research date: 2026-03-24*
