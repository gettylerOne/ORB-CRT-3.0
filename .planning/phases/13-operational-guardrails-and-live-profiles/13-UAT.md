---
phase: 13-operational-guardrails-and-live-profiles
type: uat
result: PASS
date: 2026-03-25
---

# Phase 13 User Acceptance Test

## Scope

Phase 13 delivers operational guardrails and a live profile contract for v1.1.
This UAT covers the two LIVEOPS requirements addressed in this phase.

## Acceptance Items

### UAT-13-01: Live profile contract is explicit and documented

**Criterion:** `.env.example` separates live-operation settings from verification-only controls
and the environment profile purpose is clearly stated.

**Evidence:**
- `.env.example` has a dedicated `TELEGRAM DELIVERY — LIVE OPERATION SETTINGS` section
  with commentary explaining that `ENV_PROFILE=live` triggers enforcement in services.
- `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` is placed in a `VERIFICATION-ONLY CONTROLS`
  section with a comment explicitly stating it must be empty for live use.
- Five additional section dividers make the operational surface easy to review.

**result:** PASS

---

### UAT-13-02: Live profile mismatch is rejected at service startup

**Criterion:** Services refuse to start if `env_profile=live` but Telegram is not
properly configured for live delivery.

**Evidence:**
- `services/alerter/app/config.py` and `services/worker/app/config.py` both contain
  `@model_validator(mode="after")` that rejects:
  - `env_profile=live` + `telegram_mode != live` → `ValidationError` at startup
  - `telegram_mode=live` + empty `TELEGRAM_BOT_TOKEN` → `ValidationError` at startup
  - `telegram_mode=live` + empty `TELEGRAM_CHAT_ID` → `ValidationError` at startup
- Manually verified via `py -c` invocation: both rejection paths raise with clear messages.

**result:** PASS

---

### UAT-13-03: Governance invariants are protected by explicit named tests

**Criterion:** At least one governance-sensitive routing invariant is protected more
explicitly than before Phase 13.

**Evidence:**
- `tests/unit/test_governance_guardrails.py` (6 tests, all PASS) explicitly covers:
  - ORB precedence < CRT precedence (ORB=1, CRT=2) when both fire
  - CRT blocked at router boundary when engine fires but `eligible_trade_window=False` *(new)*
  - CRT blocked at router boundary during OR window even when engine fires *(new)*
  - ORB blocked symmetrically when engine fires but window is closed *(new)*
  - CRT-only surfacing preserves precedence=2 and `route_phase=crt_alert_fired`
  - No blending: two distinct alerts with distinct IDs when both strategies fire
- Prior tests passed `fired=False` in off-hours scenarios; new tests pass `fired=True`
  to prove the routing boundary enforces the block regardless of engine state.

**result:** PASS

---

## Out of Scope (Explicitly Deferred)

| Topic | Deferred To |
|-------|-------------|
| Delivery trust validation (webhook authenticity, receipt confirmation) | Phase 14 |
| Shadow replay cutover and live shadow parity validation | Phase 15 |
| Operator runbooks, restart/rollback procedures (LIVEOPS-03) | Phase 14 |

## Overall UAT Result

**PASS** — All acceptance criteria met. Phase 13 scope is closed.
