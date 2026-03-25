# Phase 13: Operational Guardrails and Live Profiles - Context

## Purpose

Phase 13 opens v1.1 by turning the shipped v1.0 runtime into a safer operational target without redesigning strategy behavior. This phase is about guardrails, live-safe profiles, and explicit governance preservation at the configuration and operator boundary.

## Source of Truth

- `.planning/PROJECT.md`
- `.planning/REQUIREMENTS.md`
- `.planning/ROADMAP.md`
- `.planning/STATE.md`
- `.planning/milestones/v1.0-ROADMAP.md`
- `.planning/phases/10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure/10-VERIFICATION.md`
- `.planning/phases/12-shadow-replay-evidence-and-milestone-closure/12-VERIFICATION.md`

## Phase Scope

Primary requirements owned here:

- `LIVEOPS-01`
- `LIVEOPS-02`

This phase may establish operator-facing live profile/runbook material needed to support those guardrails, but it must not absorb the deeper delivery-validation lane from Phase 14 or the shadow cutover lane from Phase 15.

## Fixed Governance

The following remain unchanged and must be preserved exactly:

- ORB-first
- CRT-secondary
- CRT only after governed ORB disqualification
- no blending
- Telegram delivery-only
- no auto-execution
- first CRT alert at `crt_entry_admitted_waiting_progress`

## Current Baseline

v1.0 already proved:

- live TradingView webhook ingest
- live ORB path to Telegram delivery
- duplicate resend rejection under live-stack conditions
- CRT-P8b live alert path
- worker retry after forced failed delivery
- fresh shadow replay parity PASS tied to the rebuilt stack

Phase 13 does not need to re-prove those items from scratch. It needs to codify how live operation stays inside those proven boundaries.

## Risks to Prevent

- Live configuration drift that weakens governance or reopens non-Telegram side effects
- Ambiguous environment/profile usage between development, proof, and live operation
- Operator procedures that rely on tribal knowledge instead of explicit safe steps
- Phase creep into delivery evidence (Phase 14) or cutover decisioning (Phase 15)

## Expected Outputs

- Phase 13 plans for live profile hardening and guardrails
- explicit mapping from `LIVEOPS-01` and `LIVEOPS-02` to Phase 13 plans
- updated roadmap/state showing Phase 13 is planned and ready for execution
