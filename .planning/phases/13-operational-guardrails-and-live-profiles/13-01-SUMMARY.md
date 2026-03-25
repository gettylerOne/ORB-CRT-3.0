---
phase: 13-operational-guardrails-and-live-profiles
plan: 01
status: complete
---

# 13-01 Summary — Live Profile Contract

## What Was Done

Codified the live operational profile across `.env.example` and service config files
so that the live delivery posture is explicit, enforced, and safe by default.

### `.env.example`
- Added clear section dividers separating five distinct groups:
  `ENVIRONMENT PROFILE`, `DATABASE`, `LOGGING`, `INTERNAL SERVICE ENDPOINTS`,
  `TRADINGVIEW WEBHOOK ADAPTER`, `TELEGRAM DELIVERY — LIVE OPERATION SETTINGS`,
  `VERIFICATION-ONLY CONTROLS`, and `WORKER RETRY CONTROLS`.
- The `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` setting is now explicitly marked
  as a verification-only control that must be empty for normal live operation.
- The `ENV_PROFILE` comment explains that `live` triggers enforcement in services.

### `services/alerter/app/config.py` and `services/worker/app/config.py`
Added a `@model_validator(mode="after")` to both service configs that enforces:
1. If `env_profile=live` then `telegram_mode` must be `live` (stub delivery rejected).
2. If `telegram_mode=live` then `TELEGRAM_BOT_TOKEN` must be non-empty.
3. If `telegram_mode=live` then `TELEGRAM_CHAT_ID` must be non-empty.

Both services now raise `ValidationError` at container start time when the
live profile is misconfigured, preventing silent stub delivery in production.

## Acceptance Criteria Met

- [x] `.env.example` clearly separates live-operation settings from verification-only controls
- [x] Service config files still instantiate successfully with existing profile structure
- [x] No new runtime capability outside Telegram delivery-only is introduced
- [x] Validator confirmed: `env_profile=live` + `telegram_mode=stub` → rejected at startup
- [x] Validator confirmed: `telegram_mode=live` + empty token → rejected at startup

## Requirements Addressed

- LIVEOPS-01: live profile contract is now explicit and documented in `.env.example`
- LIVEOPS-02: enforcement in alerter and worker configs prevents misconfigured live operation
