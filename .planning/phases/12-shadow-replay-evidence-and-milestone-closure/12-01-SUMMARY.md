---
phase: 12-shadow-replay-evidence-and-milestone-closure
plan: 01
completed: 2026-03-25T19:15:00Z
status: complete
---

# Phase 12 Plan 01 Summary

## Outcome

Fresh shadow replay proof is now recorded against the rebuilt stack.

- Session day replayed: `2026-03-24`
- Fresh run_id: `8e4ab56a-51bc-4d2d-bd9a-488ec7721030`
- Replay result: `69` bars replayed, `69` matches, `0` divergences
- Persisted proof: `69` rows in `shadow_comparisons` for the fresh run_id
- Verdict output: `PARITY VERDICT: PASS`

## What Was Required

The original Phase 8 replay tooling was not directly compatible with the current live-proofed Phase 10 stack under real conditions:

1. Host-side replay could not reliably reach PostgreSQL because the compose database is not published to the host.
2. Replaying historical bars through the live production engine would resend historical Telegram alerts unless delivery was temporarily stubbed.
3. Production and shadow engines were both writing surfaced alerts into the same `alert_events` table, causing the second writer to fail on `uq_alert_events_setup_alert_type_strategy`.
4. `scripts/parity_verdict.py` passed `--session-day` into asyncpg as a raw string, which raised a date-binding `DataError`.

## Narrow Fixes Applied

- `docker-compose.shadow.yml` now isolates `shadow-engine` and `shadow-alerter` onto `orb_crt_shadow` so shadow replay can persist independently from production.
- `scripts/parity_verdict.py` now parses `session_day` with `date.fromisoformat(...)` before issuing the asyncpg query.
- `.env` was temporarily switched to `TELEGRAM_MODE=stub` only for the replay window, then restored to `TELEGRAM_MODE=live`.

## Replay Evidence

### Fresh replay

Executed from inside the Compose network against:

- production engine: `http://engine:8000`
- shadow engine: `http://shadow-engine:8000`
- comparison DB: `postgresql://orb:orbcrt_local_dev_2026@postgres:5432/orb_crt`

Observed output:

```text
Run ID: 8e4ab56a-51bc-4d2d-bd9a-488ec7721030
Found 69 bars for 2026-03-24
--- Summary ---
Run ID: 8e4ab56a-51bc-4d2d-bd9a-488ec7721030
Session day: 2026-03-24
Total bars: 69
Matches: 69
Divergences: 0
```

### Persisted `shadow_comparisons`

Observed query result:

```text
run_id                                | session_day | rows | critical_divergences
8e4ab56a-51bc-4d2d-bd9a-488ec7721030 | 2026-03-24  | 69   | 0
```

### Parity verdict

Observed output from the actual `parity_verdict.py` tool:

```text
PARITY VERDICT: PASS
  Total bars evaluated: 69  |  Critical divergences: 0  |  Non-critical divergences: 0
```

## Result

Plan 12-01 is complete. SHADOW-01 through SHADOW-04 now have fresh replay evidence tied to the current rebuilt stack rather than only older Phase 8 artifacts.
