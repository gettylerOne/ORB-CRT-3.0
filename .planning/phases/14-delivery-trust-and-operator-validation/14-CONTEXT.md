# Phase 14: Delivery Trust and Operator Validation - Context

**Gathered:** 2026-03-25
**Status:** Ready for planning

<domain>
## Phase Boundary

Turn delivery correctness, retry recovery, and evidence capture into repeatable operator-facing validation. The live proof smoke tests already exist from Phase 10; Phase 14 makes them operator-accessible procedures with structured runbooks, a bundled verification script, and an evidence-backed outcome record.

This phase owns LIVEOPS-03, DELIVERYOPS-01, DELIVERYOPS-02, and DELIVERYOPS-03.
It does NOT reopen shadow parity, strategy governance, or delivery-channel decisions — those are Phase 15 and locked v1.0 respectively.

</domain>

<decisions>
## Implementation Decisions

### Runbook Format and Depth

- Format: Markdown files with a consistent structure per procedure
- Required sections per runbook: **Purpose**, **Prerequisites**, **Exact commands**, **Expected good output**, **Failure signs**, **Troubleshooting steps**, **Rollback / safe-stop steps**
- Each command must be copy-pasteable — no hand-wavy "run the usual startup"
- Procedures to produce (minimum):
  1. Startup — bring the live stack up cleanly
  2. Health verification — confirm all services healthy before accepting live bars
  3. Telegram delivery verification — confirm a live alert delivered correctly end-to-end
  4. Retry / duplicate investigation — how to read DB state and interpret retry/dedupe outcomes
  5. Forced-failure check — exercise the retry path safely without real Telegram failure
  6. Safe restart — restart one or more services without losing delivery state
  7. Rollback / disable-delivery procedure — how to stop delivery safely if something is wrong
- Runbooks live in a dedicated location (e.g., `docs/runbooks/` or `.planning/runbooks/`) — decide at plan time based on what feels most operator-accessible

### Delivery Evidence Method

- **Primary path:** bundled verification script (not ad hoc psql)
- **Fallback path:** documented psql queries for operator who wants raw access
- "Verified" is defined as ALL of the following passing:
  1. Alert row exists in `alert_events` table for the expected instrument/alert_id
  2. Delivery-attempt rows exist in `alert_delivery_attempts` and match the alert via `alert_event_id`
  3. Final delivery state is unambiguous (`delivered` or `failed` — no stuck `retry_pending` without explanation)
  4. Telegram message content matches expected: instrument, direction, entry, stop, target
  5. No unintended duplicate delivery (dedupe key holds; no second `delivered` row for same alert_id)
- Script should print a clear PASS / FAIL verdict with supporting evidence lines
- Script should be runnable against a named `alert_event_id` or instrument+date combination

### Forced-Failure Procedure

- Produce **both** a documented operator runbook and the smoke test artifact
- The runbook documents the safe setup: set `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING`, use a test instrument name, use `telegram_mode=stub` (not real Telegram)
- The procedure must prove:
  - Failed delivery (attempt 1 `retry_pending`) is recorded correctly in DB
  - Retry behavior is correct (worker picks it up, attempt 2 becomes `delivered`)
  - Duplicate resend behavior is controlled (no duplicate alert surfaced)
  - Full evidence chain is persisted and readable
- **Do NOT require live Telegram failure against the real operator channel as the normal verification path** — stub mode is the documented safe method for this check

### Outcome Record Format

- Format: generated Markdown evidence file + terminal summary printed during script execution
- DB-backed: every claim in the record cites a DB row or query result, not a narrative statement
- Required fields in the record:
  - Date/time of validation run
  - Environment (`env_profile`, `telegram_mode`, service versions)
  - Alert ID(s) tested
  - Expected behavior (what was supposed to happen)
  - Observed behavior (what DB shows)
  - Delivery evidence (attempt rows, statuses)
  - Retry evidence (if applicable)
  - Duplicate/no-duplicate result
  - Final verdict: `TRUSTED SUCCESS` / `AMBIGUOUS` / `FAIL`
- **Trusted success** requires ALL: checks passed, content correct, DB matches delivery behavior, retry path explained and expected, no ambiguous duplicate behavior
- **Ambiguous** means ANY: mismatch between DB and Telegram, unclear retry outcome, wrong instrument/prices, unexplained duplicate sends, missing evidence chain link
- The generated file is the durable record; the terminal summary is the operator-visible signal during the run

### Claude's Discretion

- Exact runbook file locations (docs/runbooks/ vs .planning/runbooks/ vs scripts/runbooks/)
- Script language (Python preferred given existing project stack)
- Whether the verification script is a single file or small module
- Naming convention for generated evidence files (suggest timestamp-based)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Phase 14 Requirements
- `.planning/REQUIREMENTS.md` §Delivery Trust — DELIVERYOPS-01, DELIVERYOPS-02, DELIVERYOPS-03 definitions
- `.planning/REQUIREMENTS.md` §Operational Guardrails — LIVEOPS-03 definition

### Prior Live Proof Artifacts (what Phase 14 formalizes)
- `.planning/phases/10-live-proof-operational-gaps-duplicate-resend-rejection-crt-p8b-alert-path-and-worker-retry-on-forced-failure/10-VERIFICATION.md` — Phase 10 live proof evidence (what was proved, how)
- `tests/smoke/test_live_proof_duprejection_workerretry.py` — existing smoke test for duplicate rejection and worker retry (Phase 14 builds the runbook version of this)
- `tests/smoke/test_live_proof_crt_p8b_alert_path.py` — CRT-P8b alert path live proof

### Delivery Infrastructure
- `services/alerter/app/delivery.py` — alert delivery via Telegram (attempt 1)
- `services/worker/app/delivery.py` — retry delivery via Telegram
- `services/alerter/app/config.py` — live profile validator (env_profile + telegram_mode enforcement from Phase 13)
- `services/worker/app/config.py` — same validator

### Phase 13 Decisions (carry-forward)
- `.planning/phases/13-operational-guardrails-and-live-profiles/13-01-SUMMARY.md` — live profile contract; TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING is verification-only

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `tests/smoke/test_live_proof_duprejection_workerretry.py` — full working implementation of the forced-failure proof (psql helper `_psql()`, time-shift manipulation, `_require_force_retry_substring()` guard, worker `/run-once` trigger) — the runbook procedure mirrors this test logic
- `tests/smoke/test_live_proof_crt_p8b_alert_path.py` — alert path proof structure to mirror in runbook
- `services/shared/delivery/telegram.py` — send_telegram_message, TelegramConfig, classify_delivery_failure — what the verification script must account for

### Established Patterns
- Delivery state machine: `delivered` | `retry_pending` | `failed` — these are the states the verification script checks
- `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` — the existing verification-only control for safe forced-failure (instrument name must contain the substring to trigger attempt-1 failure)
- `docker compose exec -T postgres psql ...` — the existing pattern for DB inspection in smoke tests; verification script should use the same approach or a DB URL
- Worker `/run-once` endpoint — the trigger for manual retry cycle

### Integration Points
- The verification script queries `alert_events` joined to `alert_delivery_attempts` — existing schema
- Runbooks reference `docker compose up`, `docker compose exec`, service port mappings (ingestor:8001, engine:8002, alerter:8003, worker:8004)
- Evidence record is a new file artifact — no existing pattern; create under `scripts/` or `docs/runbooks/`

</code_context>

<specifics>
## Specific Ideas

- "Markdown runbooks with enough detail that I can execute them under stress without guessing" — they are operational references, not tutorials. Lean toward completeness over brevity.
- "I do not want ad hoc manual DB inspection as the main path" — the script is first-class; psql is the documented fallback.
- "Do not require live Telegram failure against the real operator channel as the normal verification path" — forced-failure procedure uses `telegram_mode=stub`.
- Evidence record should feel like a structured audit record, not a test report — TRUSTED SUCCESS / AMBIGUOUS / FAIL are operator-facing verdicts.

</specifics>

<deferred>
## Deferred Ideas

- None — discussion stayed within phase scope. Shadow cutover validation remains Phase 15.

</deferred>

---

*Phase: 14-delivery-trust-and-operator-validation*
*Context gathered: 2026-03-25*
