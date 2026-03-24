# ORB-CRT Live Alert Bot 3.0

## What This Is

A governed, alert-only trading decision system rebuilt as a containerized, PostgreSQL-backed, service-separated platform. It processes live bar-close market data, applies Chicago-session routing logic, evaluates two approved strategy lanes (ORB primary, CRT-P8b secondary), and delivers qualified structured alerts via Telegram. This is a controlled behavioral rebuild — not a strategy redesign — preserving every validated behavior from the current proven runtime.

## Core Value

Governed strategy evaluation with zero behavioral drift: the right alert fires at the right moment with a complete reconstructable audit trail, and the wrong alerts are provably suppressed.

## Requirements

### Validated

- ✓ Market data intake via TradingView webhook bridge — existing (bridge_tradingview.py)
- ✓ Chicago session governance — OR window, trade window, day reset — existing (session_clock.py)
- ✓ ORB evaluated first on every closed bar — existing (orb_live_detector.py)
- ✓ CRT evaluated in parallel during eligible trade window — existing (strategy_router.py)
- ✓ Off-hours CRT blocking — both strategies blocked outside eligible_trade_window — existing
- ✓ OR-window CRT blocking — CRT blocked during 08:30–08:45 CT OR build — existing
- ✓ CRT first alert fires at `crt_entry_admitted_waiting_progress` only — existing (crt_live_detector.py)
- ✓ No duplicate first-alert generation per setup — existing (alert_id dedup in crt_live_detector.py)
- ✓ Structured dry-run alert payloads (strategy, direction, entry, stop, target, alert_id, provisional flag) — existing
- ✓ JSONL audit log of every decision path — existing (audit_logger.py)

### Active

- [ ] Docker Compose infrastructure with service isolation (ingestor, engine, alerter, worker, postgres)
- [ ] PostgreSQL persistence replacing JSONL audit log
- [ ] Database migrations included from day one
- [ ] Structured alert event table with explicit lifecycle states (created → surfaced → delivery_pending → delivered / failed / suppressed / deduped)
- [ ] Telegram delivery with retry and idempotent dedupe
- [ ] Health endpoints on all services
- [ ] Acceptance test suite covering all A–F test cases
- [ ] Shadow-run mode: new system runs beside legacy, decisions compared before cutover
- [ ] Environment separation (.env-based, no hardcoded secrets, dev/test/shadow/live)

### Out of Scope

- Trade execution / order placement — governed non-goal; system is alert-only
- FVG in active live routing — FVG is reserve research baseline only
- Strategy redesign or ORB/CRT blending — controlled rebuild only
- ORB/CRT hybrid logic — strategies must remain governed-separate
- Stricter ORB-disqualification gate for CRT routing — operator confirmed: use current parallel evaluation model (both evaluated during eligible_trade_window)
- Telegram as a decision engine — delivery layer only
- Auto-promote CRT to ORB-certified status — CRT remains provisional

## Context

### Current proven runtime (legacy, to be preserved)
- `bridge_tradingview.py` — TradingView webhook bridge and normalizer
- `live_runner.py` — main runtime HTTP server, bar processing, routing, JSONL audit
- `strategy_router.py` — ORB-first / CRT-secondary routing, trade-window gating
- `orb_live_detector.py` — wraps `orb_bot.py` (operator will provide for rebuild)
- `crt_live_detector.py` — CRT state machine (H1/M2 bucketing, sweep-rejection setup, entry admission)
- `session_clock.py` — Chicago session governance
- `live_config.py` — env-based config
- `audit_logger.py` — JSONL audit log

### Key historical fixes preserved in rebuild target
- **Off-hours CRT router bug** (previously fixed): `outside_trade_window` must not open CRT
- **CRT first-alert timing bug** (previously fixed): alert fires at `crt_entry_admitted_waiting_progress`, not retrospective target/progress states

### Routing model decision
Operator confirmed: use current parallel-evaluation routing model. During `eligible_trade_window`, both ORB and CRT are evaluated independently on every closed bar. CRT does not require explicit ORB disqualification signal — it is blocked off-hours only.

### ORB engine
Operator will provide `orb_bot.py` from the existing project. The rebuild will port and wrap it in the new service architecture rather than reimplementing from scratch.

### Strategy governance
- `V3_ORW30 / ORB` — certified canonical benchmark / control strategy — primary
- `CRT-P8b` — active provisional CRT baseline — secondary (provisional label required on all alerts)
- `FVG-P3` — reserve research baseline only — excluded from active live flow

## Constraints

- **Tech Stack**: Python + Docker + Docker Compose + PostgreSQL — no negotiation
- **Behavioral**: All 24 behavioral invariants in `gsd_handoff/BEHAVIORAL_INVARIANTS.md` are hard constraints — architecture may change, governed behavior may not drift
- **Cutover**: New system must not replace legacy until shadow-run parity is demonstrated and acceptance tests A–F pass
- **Secrets**: No hardcoded credentials — `.env`-based config with explicit environment separation
- **Strategy scope**: No strategy redesign — this is a controlled behavioral rewrite
- **Telegram timing**: Telegram delivery not yet live in legacy; rebuild enables it with full dedupe and retry lifecycle

## Key Decisions

| Decision | Rationale | Outcome |
|----------|-----------|---------|
| Parallel evaluation routing (both strategies during eligible_trade_window) | Operator confirmed — matches current live behavior, not the stricter PDS/TDS model | — Pending |
| ORB engine via ported orb_bot.py | Operator will supply source; avoids reimplementation risk | — Pending |
| PostgreSQL replaces JSONL audit | Structured queries, delivery lifecycle, replayable audit | — Pending |
| Shadow-run gate before cutover | No behavioral regression allowed; parity must be demonstrated | — Pending |

---
*Last updated: 2026-03-24 after initialization*
