BEHAVIORAL_INVARIANTS.md

## Purpose
These invariants define the behaviors that must remain true in the GSD rebuild. They are higher priority than implementation preference, code style, or convenience.

## Strategy hierarchy invariants

### 1. ORB is always primary
`V3_ORW30 / ORB` must always be evaluated first as the certified canonical benchmark / control strategy.

### 2. CRT-P8b is always secondary
`CRT-P8b` must only be evaluated as a secondary strategy after ORB is not usable under ORB’s own governed rules.

### 3. FVG is excluded from active live flow
`FVG-P3` remains a reserve research baseline only and must not appear as an active decision lane in the live alert flow.

### 4. No strategy blending
ORB and CRT must remain separate governed systems.
The rebuild must not:
- merge ORB and CRT entry logic
- let ORB failure modify CRT rules
- let CRT logic rescue or reinterpret ORB
- create hybrid setups

## Session and timing invariants

### 5. Closed bars only
All live evaluation must be based on closed bars only.
No strategy decision may be based on incomplete bars.

### 6. Timezone handling
Session logic must be governed in `America/Chicago`.

### 7. OR window behavior
The runtime must preserve ORB’s governed OR window behavior:
- 08:30–08:45 CT is OR building time
- ORB should be in a building state during that interval
- CRT must remain blocked during that interval

### 8. Trade window behavior
Strategies may only surface alerts during the governed tradeable session context.
Off-hours, pre-session, and post-session runtime activity must not produce live alerts.

## Routing invariants

### 9. Off-hours ORB inactivity must not activate CRT
Generic ORB inactivity such as `outside_trade_window` must never make CRT eligible.

### 10. CRT requires same-day ORB disqualification
CRT can only become eligible after a same-day ORB disqualification state inside the governed session/day context.

### 11. Router must remain auditable
The routing layer must make it reconstructable why:
- ORB stayed primary
- CRT stayed blocked
- CRT became eligible
- an alert surfaced or did not surface

## CRT alert invariants

### 12. First CRT alert must fire at entry admission
The first CRT alert must fire at:
- `crt_entry_admitted_waiting_progress`

This is the earliest actionable live state where direction, entry, stop, and target are concretely formed.

### 13. Later CRT states are audit-only for first-alert purposes
The first CRT alert must not be generated from later retrospective or follow-up states such as:
- `target_reached`
- `early_progress_checkpoint`
- `crt_waiting_progress_checkpoint`
- `crt_progress_checkpoint_failed`
- `crt_stopped_before_qualification`

Those states may be logged for audit/progression only.

### 14. No duplicate first-alert generation
Once the first CRT alert has been surfaced for a setup, later state transitions must not generate another “initial” alert for that same setup.

## Alerting invariants

### 15. Telegram is delivery only
Telegram delivery must never decide whether a setup is valid.
Decision logic belongs only in the strategy engine / router.

### 16. Strategy identity must be explicit
Every surfaced alert must clearly identify:
- strategy name
- instrument
- timestamp
- direction
- entry
- stop
- target

### 17. CRT must remain labeled provisional
Every CRT alert must make clear that CRT-P8b is provisional.
It must not be presented as certified-equivalent to ORB.

### 18. Alert-only system
No trade execution or order placement is allowed in the active rebuild target.
The rebuilt system must remain alert-only unless a future governed project explicitly changes scope.

## Audit and observability invariants

### 19. Every decision path must remain reconstructable
The system must preserve an auditable sequence for:
- bar received
- session state
- ORB reviewed
- CRT reviewed
- routing outcome
- alert surfaced / suppressed
- delivery attempt / success / failure

### 20. Suppressed and blocked states must be logged
The rebuild must not only log alerts.
It must also log why alerts were not surfaced.

### 21. Data persistence must support replayable reasoning
The stored event model must support reconstructing:
- what the runtime knew at the time
- what strategy state it was in
- why an alert did or did not fire

## Rebuild discipline invariants

### 22. Architecture may improve; governed behavior may not drift
The GSD rebuild may change:
- service decomposition
- storage layer
- logging implementation
- code organization
- deployment shape

It may not silently drift from the governed behavior recorded in the current validated system.

### 23. Acceptance tests outrank implementation preference
If an implementation choice conflicts with accepted behavior, the behavior wins.

### 24. Shadow-run parity before cutover
The rebuilt system must be able to run in shadow mode and demonstrate behavioral parity against the current bot before cutover.