# Phase 14: Delivery Trust and Operator Validation - Research

**Researched:** 2026-03-25
**Domain:** Operator runbooks, delivery verification scripting, evidence capture
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Runbook Format and Depth**
- Format: Markdown files with a consistent structure per procedure
- Required sections per runbook: Purpose, Prerequisites, Exact commands, Expected good output, Failure signs, Troubleshooting steps, Rollback / safe-stop steps
- Each command must be copy-pasteable — no hand-wavy "run the usual startup"
- Procedures to produce (minimum):
  1. Startup — bring the live stack up cleanly
  2. Health verification — confirm all services healthy before accepting live bars
  3. Telegram delivery verification — confirm a live alert delivered correctly end-to-end
  4. Retry / duplicate investigation — how to read DB state and interpret retry/dedupe outcomes
  5. Forced-failure check — exercise the retry path safely without real Telegram failure
  6. Safe restart — restart one or more services without losing delivery state
  7. Rollback / disable-delivery procedure — how to stop delivery safely if something is wrong
- Runbooks live in a dedicated location (decide at plan time: docs/runbooks/ vs .planning/runbooks/ vs scripts/runbooks/)

**Delivery Evidence Method**
- Primary path: bundled verification script (not ad hoc psql)
- Fallback path: documented psql queries for operator who wants raw access
- "Verified" is defined as ALL of the following passing:
  1. Alert row exists in `alert_events` for the expected instrument/alert_id
  2. Delivery-attempt rows exist in `alert_delivery_attempts` matching the alert via `alert_event_id`
  3. Final delivery state is unambiguous (`delivered` or `failed` — no stuck `retry_pending` without explanation)
  4. Telegram message content matches expected: instrument, direction, entry, stop, target
  5. No unintended duplicate delivery (dedupe key holds; no second `delivered` row for same alert_id)
- Script prints clear PASS / FAIL verdict with supporting evidence lines
- Script runnable against a named `alert_event_id` or instrument+date combination

**Forced-Failure Procedure**
- Produce BOTH a documented operator runbook AND the smoke test artifact
- Runbook documents safe setup: `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING`, test instrument name, `telegram_mode=stub`
- Must prove: attempt-1 `retry_pending` recorded, retry advances to `delivered`, no duplicate alert, full evidence chain persisted
- Do NOT require live Telegram failure against the real operator channel — stub mode is the documented safe method

**Outcome Record Format**
- Format: generated Markdown evidence file + terminal summary printed during script execution
- DB-backed: every claim cites a DB row or query result
- Required fields: date/time of validation run, environment (env_profile, telegram_mode, service versions), alert ID(s) tested, expected behavior, observed behavior, delivery evidence (attempt rows, statuses), retry evidence (if applicable), duplicate/no-duplicate result, final verdict
- Verdicts: `TRUSTED SUCCESS` / `AMBIGUOUS` / `FAIL`
- Trusted success: ALL checks passed, content correct, DB matches delivery behavior, retry path explained, no ambiguous duplicates
- Ambiguous: ANY mismatch between DB and Telegram, unclear retry, wrong prices, unexplained duplicates, missing evidence chain link

### Claude's Discretion
- Exact runbook file locations (docs/runbooks/ vs .planning/runbooks/ vs scripts/runbooks/)
- Script language (Python preferred given existing project stack)
- Whether the verification script is a single file or small module
- Naming convention for generated evidence files (suggest timestamp-based)

### Deferred Ideas (OUT OF SCOPE)
- None — discussion stayed within phase scope. Shadow cutover validation remains Phase 15.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| LIVEOPS-03 | Operator-facing runbooks/checklists define safe startup, restart, rollback, and replay procedures for the live stack without requiring ad hoc tribal knowledge | Runbook structure, exact Docker compose commands, service port map, health endpoints all verified from codebase |
| DELIVERYOPS-01 | Telegram alert delivery correctness is operator-verifiable from persisted evidence, including dedupe outcomes, retry states, and final delivery status | Full DB schema for `alert_events` + `alert_delivery_attempts` verified; delivery state machine is `delivered` / `retry_pending` / `failed_terminal` |
| DELIVERYOPS-02 | A forced failed-delivery path can be exercised safely in an operational environment to prove retry recovery without causing duplicate live sends | `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` mechanism confirmed in `services/shared/delivery/telegram.py`; smoke test pattern confirmed in `test_live_proof_duprejection_workerretry.py` |
| DELIVERYOPS-03 | Live alert validation distinguishes trusted operational success from partial or ambiguous success by requiring explicit evidence capture, not narrative confirmation | Verdict taxonomy (TRUSTED SUCCESS / AMBIGUOUS / FAIL) and evidence record spec fully defined in CONTEXT.md; parallel to `parity_verdict.py` pattern in `scripts/` |
</phase_requirements>

---

## Summary

Phase 14 is entirely a tooling and documentation phase — no new production logic, no schema changes, no new services. The live proof machinery already exists (Phase 10); this phase formalizes it into repeatable operator procedures with structured runbooks, a Python verification script, and a durable evidence record format.

The technical domain is: Python scripting using the existing psql-via-subprocess pattern (already established in smoke tests), Markdown runbook authoring with strict structural requirements, and a file-based evidence record system. All integration points — DB schema, delivery state machine, service port map, Docker compose commands, forced-failure mechanism — are fully verified from the existing codebase with HIGH confidence.

The key architecture decision at plan time is runbook location. `docs/runbooks/` is recommended as the operator-accessible choice (separate from planning artifacts, parallel to `scripts/`). The verification script belongs in `scripts/` alongside `parity_verdict.py`.

**Primary recommendation:** Write `scripts/verify_delivery.py` as a single Python script (mirroring `parity_verdict.py` in pattern), produce seven Markdown runbooks under `docs/runbooks/`, and generate timestamped evidence files under `docs/runbooks/evidence/` or `scripts/evidence/`.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python 3.12 | 3.12 (project required) | Verification script | Already the project runtime; all existing scripts in Python |
| subprocess | stdlib | psql command execution | Identical to existing smoke test `_psql()` pattern |
| asyncpg | installed (pyproject.toml test dep) | Optional direct DB access if script needs async queries | Already in project; used by `parity_verdict.py` |
| argparse | stdlib | CLI interface for verification script | Used by `parity_verdict.py`; no new dependency |
| pathlib | stdlib | Evidence file path handling | Already used throughout smoke tests |
| datetime / zoneinfo | stdlib | Timestamps for evidence records | Already used throughout; `ZoneInfo("America/Chicago")` is the project convention |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| json | stdlib | Evidence record serialization | Evidence Markdown will cite JSON-structured DB rows |
| sys | stdlib | Exit codes (0 = PASS, 1 = FAIL) | Mirror `parity_verdict.py` exit code convention |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| subprocess psql | SQLAlchemy async | psql subprocess is the established smoke test pattern; avoids adding test-mode DB URL wiring to the script; simpler for an operator tool |
| Single script file | Small module under scripts/ | Single file is easier for an operator to read and copy; use unless script grows beyond ~250 lines |
| docs/runbooks/ | .planning/runbooks/ | `.planning/` is planning artifacts; `docs/` is operator-facing; use `docs/runbooks/` |

**Installation:** No new dependencies required. All standard library or already present in `pyproject.toml`.

---

## Architecture Patterns

### Recommended Project Structure

```
docs/
└── runbooks/
    ├── 01-startup.md
    ├── 02-health-verification.md
    ├── 03-telegram-delivery-verification.md
    ├── 04-retry-duplicate-investigation.md
    ├── 05-forced-failure-check.md
    ├── 06-safe-restart.md
    ├── 07-rollback-disable-delivery.md
    └── evidence/
        └── YYYYMMDD-HHMMSS-verify-<instrument>.md   (generated)

scripts/
├── parity_verdict.py          (existing)
└── verify_delivery.py         (new — Phase 14)
```

### Pattern 1: Verification Script Structure (mirror parity_verdict.py)

**What:** Standalone CLI Python script with argparse, DB queries via subprocess psql, PASS/FAIL exit codes, and evidence file generation.

**When to use:** The delivery verification entry point — called by operator and referenced in runbooks.

**Example (from existing parity_verdict.py pattern):**
```python
# Source: scripts/parity_verdict.py (existing project pattern)
def main() -> None:
    parser = argparse.ArgumentParser(description="Verify alert delivery evidence.")
    parser.add_argument("--alert-event-id", type=int, help="Alert event ID to verify")
    parser.add_argument("--instrument", help="Instrument name to verify")
    parser.add_argument("--date", metavar="YYYY-MM-DD", help="Session day filter")
    parser.add_argument("--output-dir", default="docs/runbooks/evidence",
                        help="Directory for generated evidence files")
    args = parser.parse_args()
    result = run_verification(args)
    if result["verdict"] == "TRUSTED SUCCESS":
        print("DELIVERY VERDICT: TRUSTED SUCCESS")
        sys.exit(0)
    elif result["verdict"] == "AMBIGUOUS":
        print("DELIVERY VERDICT: AMBIGUOUS", file=sys.stderr)
        sys.exit(1)
    else:
        print("DELIVERY VERDICT: FAIL", file=sys.stderr)
        sys.exit(1)
```

### Pattern 2: DB Query via Subprocess Psql

**What:** The `_psql()` pattern from smoke tests — run psql via `docker compose exec -T postgres psql` with pipe-delimited output.

**When to use:** All DB reads in the verification script. Operator does not need a DB URL on the command line; Docker compose provides the connection.

**Example (from test_live_proof_duprejection_workerretry.py):**
```python
# Source: tests/smoke/test_live_proof_duprejection_workerretry.py
def _psql(sql: str) -> list[str]:
    result = subprocess.run(
        ["docker", "compose", "exec", "-T", "postgres", "psql",
         "-U", postgres_user, "-d", postgres_db,
         "-t", "-A", "-F", "|", "-c", sql],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]
```

### Pattern 3: Runbook Section Structure (all seven runbooks)

**What:** Every runbook follows the locked seven-section format.

**When to use:** All runbook files.

```markdown
# Runbook: [Procedure Name]

## Purpose
[One paragraph — what this procedure accomplishes and when to use it]

## Prerequisites
- [ ] Docker stack is running (or specify when it must NOT be running)
- [ ] `.env` has been configured for target profile (dev/shadow/live)
- [ ] [any other specific preconditions]

## Exact Commands
\`\`\`bash
# Step 1: [description]
docker compose up -d

# Step 2: [description]
docker compose ps
\`\`\`

## Expected Good Output
[Exact expected output or key indicators of success]

## Failure Signs
- [Specific failure indicator and what it means]

## Troubleshooting Steps
1. [Specific diagnostic step with command]
2. [Next step]

## Rollback / Safe-Stop Steps
\`\`\`bash
# To stop safely without losing state:
docker compose stop alerter worker
\`\`\`
```

### Pattern 4: Evidence Record Format

**What:** Generated Markdown file capturing the full verification outcome with DB-cited evidence.

**When to use:** Output of `scripts/verify_delivery.py` for every run.

```markdown
# Delivery Verification Evidence Record

**Generated:** 2026-03-25T14:30:00Z
**Environment:** env_profile=dev | telegram_mode=stub
**Alert ID:** <alert_id>
**Instrument:** MES-TEST-abc123

## Expected Behavior
Alert row in alert_events, one attempt_number=1 delivered row, no duplicates.

## Alert Event Evidence
| Field | Value |
|-------|-------|
| id | 42 |
| instrument | MES-TEST-abc123 |
| strategy | CRT-P8b |
| dedupe_key | <value> |
| provisional | true |

## Delivery Attempt Evidence
| attempt_number | delivery_status | attempted_at |
|---------------|-----------------|--------------|
| 1 | delivered | 2026-03-25T14:29:55Z |

## Duplicate Check
No second `delivered` row found for alert_id=<value>. PASS.

## Content Check
sent_text contains: instrument=..., direction=..., entry=..., stop=..., target=...

---
**VERDICT: TRUSTED SUCCESS**
```

### Anti-Patterns to Avoid

- **Narrative claims without DB citation:** Every verdict line must cite a specific DB row, count, or query result.
- **Requiring live Telegram failure for forced-failure runbook:** The runbook must use `telegram_mode=stub` + `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING`.
- **Runbooks that say "start the stack":** Every command must be copy-pasteable. No shorthand references.
- **Single verification that checks only final state:** Must check intermediate states too — `retry_pending` row existence is part of the forced-failure proof, not just `delivered`.
- **Writing runbooks to docs/ without explaining how to find them:** Runbook index or README cross-reference should be noted.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| DB connectivity in verification script | Custom DB URL wiring | subprocess psql via docker compose exec | Already the proven pattern; no credentials to manage separately |
| Retry backoff timing in forced-failure runbook | Custom sleep timing | Time-shift via SQL UPDATE (established in smoke test) | Worker backoff is `base_backoff_seconds * 2^(attempt-1)`; time-shift is the clean way to satisfy backoff without waiting |
| Telegram content verification | Parsing Telegram API | Read `provider_response->>'sent_text'` from DB | The alerter stores `sent_text` in the JSONB `provider_response` column already |
| Evidence file timestamping | Custom clock logic | `datetime.now(ZoneInfo("America/Chicago")).strftime(...)` | Project convention; consistent with all other timestamps |

**Key insight:** The verification script queries data that is already persisted. There is no new instrumentation needed — the DB schema captures everything required for DELIVERYOPS-01 and DELIVERYOPS-03.

---

## Common Pitfalls

### Pitfall 1: Worker Backoff Window Not Satisfied

**What goes wrong:** The forced-failure runbook instructs the operator to run the worker `/run-once` endpoint, but the worker's backoff window (`WORKER_BASE_BACKOFF_SECONDS=30`) has not elapsed, so no candidates are returned and the retry never fires.

**Why it happens:** `get_retry_candidates()` in `services/worker/app/repository.py` filters by `next_attempt_at = attempted_at + base_backoff_seconds * 2^(attempt-1)`. If called too quickly after attempt 1, no candidates match.

**How to avoid:** The forced-failure runbook must include the time-shift step:
```sql
UPDATE alert_delivery_attempts
SET attempted_at = attempted_at - interval '60 seconds'
WHERE delivery_status = 'retry_pending'
  AND alert_event_id = <id>;
```
This is exactly what the smoke test does (`test_liveproof_worker_retry_after_forced_failure`). The runbook mirrors this step.

**Warning signs:** `POST /run-once` returns `{"processed": [], "count": 0}` after the forced failure.

### Pitfall 2: `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` Left Set in Live Operation

**What goes wrong:** If the operator leaves this env var non-empty when running a live session, ALL alerts whose instrument contains the substring will have attempt 1 forced to `retry_pending` — effectively suppressing delivery for those instruments.

**Why it happens:** The hook fires at `attempt_number == 1` in `send_telegram_message()` for any instrument matching the substring. The Phase 13 contract marks this as verification-only, but an operator may forget to clear it.

**How to avoid:** Runbook 05 (forced-failure check) must include a reset step that explicitly sets `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING=` (empty) and restarts affected services before declaring the check complete.

**Warning signs:** Post-check, `alert_delivery_attempts` shows `retry_pending` rows for instruments that do NOT contain `RETRY` or the test substring.

### Pitfall 3: Ambiguous Verdict Due to `retry_pending` Without Explanation

**What goes wrong:** The verification script finds a `retry_pending` row without a subsequent `delivered` row, issues an AMBIGUOUS verdict, but the operator doesn't know whether this is a timing issue (worker hasn't fired yet) or a genuine stuck delivery.

**Why it happens:** The CONTEXT.md definition of AMBIGUOUS includes "unclear retry outcome." If the worker poll loop hasn't run since the alert fired, there may legitimately be no attempt 2 yet.

**How to avoid:** The verification script should distinguish between:
1. `retry_pending` AND `now - attempted_at > WORKER_RETRY_WINDOW_SECONDS` → FAIL (expired retry window, delivery permanently missed)
2. `retry_pending` AND within window → AMBIGUOUS with specific message: "retry pending, within window, re-run after worker next cycle"

**Warning signs:** AMBIGUOUS verdict with `attempted_at` timestamp within the last 30 seconds.

### Pitfall 4: Dedupe Key Checked Incorrectly

**What goes wrong:** Operator claims "no duplicates" but only checks for two `delivered` rows with the same `alert_id`. The dedupe key constraint is on `(setup_id, alert_type, strategy)` via `uq_alert_events_setup_alert_type_strategy` and separately `uq_alert_events_dedupe_key`.

**Why it happens:** The `alert_events` table has TWO uniqueness constraints protecting against duplicates. Checking only `alert_id` misses the scenario where a different `alert_id` fires for the same setup.

**How to avoid:** The verification script must check:
```sql
SELECT count(*) FROM alert_events
WHERE dedupe_key = '<key>';
-- Must return exactly 1
SELECT count(*) FROM alert_delivery_attempts
WHERE alert_event_id = <id> AND delivery_status = 'delivered';
-- Must return exactly 1
```

### Pitfall 5: Evidence File Generated Without DB Values

**What goes wrong:** Evidence file contains placeholder values or narrative statements ("delivery appeared to succeed") instead of actual DB row content.

**Why it happens:** Script writes the file before completing all DB queries, or a query returns empty and the script continues without flagging the gap.

**How to avoid:** All DB queries must succeed and return non-empty results before writing the evidence file. A query returning empty rows must result in FAIL verdict, not a partial evidence record.

---

## Code Examples

Verified patterns from the existing codebase:

### Full Delivery State Query (alert + attempts joined)

```sql
-- Source: inferred from test_live_proof_duprejection_workerretry.py pattern
SELECT e.id, e.instrument, e.strategy, e.alert_id, e.dedupe_key,
       e.provisional, e.direction, e.entry, e.stop, e.target,
       e.surfaced_at
FROM alert_events e
WHERE e.instrument = '<instrument>'
ORDER BY e.id;

SELECT d.attempt_number, d.delivery_status, d.attempted_at,
       d.provider_response->>'sent_text' AS sent_text
FROM alert_delivery_attempts d
JOIN alert_events e ON e.id = d.alert_event_id
WHERE e.instrument = '<instrument>'
ORDER BY d.id;
```

### Dedupe Check

```sql
-- Source: inferred from UniqueConstraint on alert_events (models.py)
SELECT count(*) FROM alert_events
WHERE dedupe_key = '<dedupe_key>';

SELECT count(*) FROM alert_delivery_attempts
WHERE alert_event_id = <id> AND delivery_status = 'delivered';
```

### Retry Candidate Check (mirrors worker logic)

```sql
-- Source: services/worker/app/repository.py get_retry_candidates()
SELECT d.id, d.attempt_number, d.delivery_status, d.attempted_at
FROM alert_delivery_attempts d
JOIN alert_events e ON e.id = d.alert_event_id
WHERE e.instrument = '<instrument>'
  AND d.delivery_status = 'retry_pending'
ORDER BY d.id;
```

### Time-Shift for Forced-Failure Runbook

```sql
-- Source: tests/smoke/test_live_proof_duprejection_workerretry.py
UPDATE alert_delivery_attempts
SET attempted_at = attempted_at - interval '60 seconds'
WHERE id IN (
  SELECT d.id
  FROM alert_delivery_attempts d
  JOIN alert_events e ON e.id = d.alert_event_id
  WHERE e.instrument = '<test_instrument>'
    AND d.delivery_status = 'retry_pending'
);
```

### Service Health Checks (all endpoints)

```bash
# Source: docker-compose.yml port mappings + /health endpoints confirmed in services
curl -s http://localhost:8001/health  # ingestor
curl -s http://localhost:8002/health  # engine
curl -s http://localhost:8003/health  # alerter
curl -s http://localhost:8004/health  # worker

# Ready check (includes DB connectivity)
curl -s http://localhost:8001/ready
curl -s http://localhost:8002/ready
curl -s http://localhost:8003/ready
curl -s http://localhost:8004/ready
```

### Worker Manual Retry Trigger

```bash
# Source: services/worker/app/main.py POST /run-once
curl -s -X POST http://localhost:8004/run-once
# Expected: {"processed": [...], "count": N}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Ad hoc psql for delivery inspection | Bundled verification script | Phase 14 (this phase) | Operator gets structured PASS/FAIL instead of reading raw rows |
| Implicit live proof via smoke tests | Explicit operator runbooks | Phase 14 (this phase) | Procedures are repeatable under stress without tribal knowledge |
| Narrative verification confirmation | DB-backed evidence record with verdict taxonomy | Phase 14 (this phase) | Distinguishes TRUSTED SUCCESS from AMBIGUOUS ambiguity |

**Deprecated/outdated:**
- Ad hoc psql inspection as the primary verification path: replaced by `scripts/verify_delivery.py`. Psql queries remain as documented fallback only.

---

## Open Questions

1. **Evidence file location: `docs/runbooks/evidence/` vs `scripts/evidence/`**
   - What we know: scripts/ already exists with `parity_verdict.py`; docs/ does not yet exist
   - What's unclear: Operator mental model — will the operator look in `docs/` first or `scripts/` first?
   - Recommendation: Create `docs/runbooks/` for runbooks (operator-facing documentation), generate evidence files to `docs/runbooks/evidence/`. The script lives in `scripts/` but writes evidence to `docs/`.

2. **Verification script scope: single alert_event_id vs latest-for-instrument**
   - What we know: CONTEXT.md says "runnable against a named alert_event_id or instrument+date combination"
   - What's unclear: Which mode is the primary operator workflow?
   - Recommendation: Support both modes with `--alert-event-id` (exact) and `--instrument` + optional `--date` (latest match). When both omitted, print usage and exit.

3. **Service version capture in evidence record**
   - What we know: Evidence record must include service versions per CONTEXT.md
   - What's unclear: No service version endpoint exists; Docker image tags or git SHA would need to be queried
   - Recommendation: Use `docker compose ps --format json` or `docker inspect` to capture image digests, or simply record git SHA via `git rev-parse HEAD`. Git SHA is simpler and always available.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (pyproject.toml `[tool.pytest.ini_options]`) |
| Config file | `pyproject.toml` |
| Quick run command | `pytest tests/unit/ -x -q` |
| Full suite command | `pytest tests/ -m "not smoke" -q` |
| Smoke suite command | `pytest tests/smoke/ -m smoke -q` (requires running Docker stack) |

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| LIVEOPS-03 | Runbooks exist with required sections | manual | N/A — content review | Wave 0: create files |
| DELIVERYOPS-01 | Verification script finds alert + delivery rows and issues verdict | unit | `pytest tests/unit/test_verify_delivery.py -x` | Wave 0 gap |
| DELIVERYOPS-01 | Script handles missing alert_id gracefully (FAIL verdict) | unit | `pytest tests/unit/test_verify_delivery.py::test_missing_alert_fail -x` | Wave 0 gap |
| DELIVERYOPS-02 | Forced-failure runbook procedure produces retry_pending then delivered | smoke | `pytest tests/smoke/test_live_proof_duprejection_workerretry.py -m smoke -x` | Exists |
| DELIVERYOPS-03 | Evidence record file is generated with correct fields | unit | `pytest tests/unit/test_verify_delivery.py::test_evidence_record_fields -x` | Wave 0 gap |
| DELIVERYOPS-03 | AMBIGUOUS verdict when retry_pending with no delivered follow-up | unit | `pytest tests/unit/test_verify_delivery.py::test_ambiguous_verdict -x` | Wave 0 gap |

### Sampling Rate

- **Per task commit:** `pytest tests/unit/test_verify_delivery.py -x -q`
- **Per wave merge:** `pytest tests/ -m "not smoke" -q`
- **Phase gate:** Full unit suite green + smoke test `test_liveproof_worker_retry_after_forced_failure` passes before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/unit/test_verify_delivery.py` — unit tests for verdict logic, evidence record structure, argument parsing (no Docker required)
- [ ] `docs/runbooks/` directory — seven runbook files
- [ ] `scripts/verify_delivery.py` — main verification script

*(All existing test infrastructure is sufficient; no new framework install required.)*

---

## Sources

### Primary (HIGH confidence)

- `services/shared/delivery/telegram.py` — delivery state machine, forced-failure hook, `DELIVERED`/`TRANSIENT_FAILURE`/`TERMINAL_FAILURE` constants verified directly
- `services/shared/db/models.py` — `AlertEvent` and `AlertDeliveryAttempt` schema verified directly; all column names confirmed
- `services/worker/app/repository.py` — retry candidate query logic, backoff formula (`base_backoff_seconds * 2^(attempt-1)`), retry window expiry confirmed
- `services/worker/app/main.py` — `/run-once` endpoint confirmed; worker poll loop behavior confirmed
- `services/alerter/app/delivery.py` + `services/worker/app/delivery.py` — `format_telegram_message()` / `format_retry_message()` output format confirmed
- `tests/smoke/test_live_proof_duprejection_workerretry.py` — `_psql()` pattern, time-shift approach, and forced-failure proof flow all verified
- `scripts/parity_verdict.py` — CLI script pattern, exit code convention, argparse usage all verified
- `docker-compose.yml` — port mappings: ingestor:8001, engine:8002, alerter:8003, worker:8004 confirmed
- `.env.example` — `TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING` placement and comment confirmed
- `pyproject.toml` — pytest config, asyncio_mode=auto, smoke marker definition confirmed

### Secondary (MEDIUM confidence)

- `.planning/phases/13-operational-guardrails-and-live-profiles/13-01-SUMMARY.md` — live profile contract carry-forward; `env_profile=live` enforcement behavior confirmed
- `.planning/phases/10-live-proof-operational-gaps-*/10-VERIFICATION.md` — prior live proof evidence; confirms what Phase 14 formalizes

### Tertiary (LOW confidence)

- None.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all Python stdlib; no external dependencies; all patterns taken directly from existing code
- Architecture: HIGH — delivery state machine, DB schema, port map, psql pattern all verified from source
- Pitfalls: HIGH — backoff window pitfall, forced-failure env var pitfall, and dedupe check pitfall all grounded in actual code paths
- Runbook content: HIGH — all required commands verified against docker-compose.yml, service endpoints, and DB schema

**Research date:** 2026-03-25
**Valid until:** 2026-06-25 (stable domain — Python stdlib, Postgres, Docker compose patterns; no fast-moving dependencies)
