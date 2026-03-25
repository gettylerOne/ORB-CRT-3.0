# ORB-CRT Live Alert Bot 3.0

## What This Is

A governed, alert-only trading decision system rebuilt as a containerized, PostgreSQL-backed, service-separated platform. It ingests live TradingView bars, applies Chicago-session governance, evaluates ORB first and CRT second under the existing governance rules, and delivers qualified alerts to Telegram with persisted audit and delivery state.

## Current State

- Shipped version: `v1.0`
- Shipped date: `2026-03-25`
- Status: live rebuild complete, milestone audit passed
- Archive:
  `.planning/milestones/v1.0-ROADMAP.md`
  `.planning/milestones/v1.0-REQUIREMENTS.md`
  `.planning/milestones/v1.0-MILESTONE-AUDIT.md`

## Core Value

Governed strategy evaluation with zero behavioral drift: the right alert fires at the right moment with a complete reconstructable audit trail, and the wrong alerts are provably suppressed.

## Validated in v1.0

- TradingView webhook ingest to normalized persisted bars
- Chicago session governance and audit persistence
- ORB-first routing with CRT-secondary governance preserved
- CRT first alert preserved at `crt_entry_admitted_waiting_progress`
- Telegram delivery lifecycle with dedupe and retry
- Live proof for duplicate resend rejection, CRT-P8b alert delivery, and worker retry after forced failed delivery
- Fresh shadow replay parity proof with `69` matches, `0` critical divergences, and recorded `PARITY VERDICT: PASS`

## Current Milestone: v1.1 Live Alert Operationalization

**Goal:** Move the rebuilt ORB/CRT system from planning-complete into governed live operation with trusted alert delivery and evidence-backed validation.

**Target features:**
- Telegram delivery-only alerting in live operation with trusted dedupe and retry behavior
- Live-safe operational guardrails that preserve ORB-first / CRT-secondary routing from v1.0
- Shadow replay and verification evidence used as an explicit cutover gate before full operational trust

## Next Milestone Goals

- Operationalize the shipped v1.0 runtime without changing governance
- Turn live proof into repeatable operator procedure instead of one-off validation
- Preserve parity and verification as mandatory prerequisites for broader cutover confidence

## Out of Scope

- Trade execution or broker connectivity
- ORB/CRT blending or hybrid logic
- Auto-promotion of CRT to ORB-equivalent status
- Telegram as a decision engine instead of a delivery layer

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| PostgreSQL replaced JSONL audit as the system record | Structured queries, delivery lifecycle, replayability, and milestone traceability required it | Good |
| Shadow replay remained a hard cutover gate | Behavioral drift had to be disproven, not assumed | Good |
| TradingView to Telegram remained delivery-only | Governance forbids auto-execution | Good |
| Shadow services were isolated onto `orb_crt_shadow` for representative replay | Shared app tables made parity replay invalid once surfaced alerts existed | Good |
| v1.1 should operationalize the shipped system without reopening strategy governance | The next milestone is about trusted live operation, not redesign | Pending |

---
*Last updated: 2026-03-25 after v1.1 milestone initialization*
