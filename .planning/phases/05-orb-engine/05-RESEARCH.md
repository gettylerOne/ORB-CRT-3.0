# Phase 5: ORB Engine - Research

**Researched:** 2026-03-24
**Domain:** Faithful ORB engine port into the existing FastAPI/SQLAlchemy engine service
**Confidence:** MEDIUM

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- ORB remains the certified canonical benchmark and must be evaluated as the primary strategy.
- Phase 5 must preserve governed ORB behavior with zero silent drift from the proven runtime.
- Closed bars only; no incomplete-bar decision path is allowed.
- Chicago session handling from Phase 4 is the governing time context.
- OR window behavior must be preserved: `08:30-08:44` CT is OR-building time.
- ORB disqualification behavior must be preserved, including same-day `or_width_invalid` handling.
- ORB and CRT must remain separate governed systems with no blending.
- Phase 5 must not introduce CRT logic, routing outcomes, surfaced alerts, Telegram delivery, or trade execution.
- ORB decisions must persist to `strategy_decisions` with foreign keys to `session_snapshot` and `market_bar`.

### Planning Constraints

- The legacy `orb_bot.py` source is not present in this workspace at planning time.
- The plan must treat receipt of the operator-supplied ORB source as a prerequisite or explicit read-first dependency for any faithful port work.
- Requirements mapped to this phase are `ORB-01` through `ORB-06`, and acceptance focus is `B1-B2`.
- Phase 4 has already proven session classification and per-bar `session_snapshot` persistence.

### Claude's Discretion

- exact internal module layout for ORB port code under `services/engine/app`
- whether Phase 5 is split into one or multiple execution plans
- exact replay/test harness design, as long as it proves governed ORB states without introducing CRT behavior

### Deferred Ideas (OUT OF SCOPE)

- CRT engine implementation and first-alert timing invariants
- router eligibility and precedence persistence
- surfaced alert generation and delivery lifecycle
- shadow parity and cutover logic
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| ORB-01 | ORB engine ported from `orb_bot.py` `OrbEngine.on_bar()` into engine service with no behavioral change | Treat legacy source receipt as Plan 0 prerequisite; port logic as a whole unit, not from acceptance-test inference |
| ORB-02 | Preserve `building_or` phase and OR high/low accumulation during `08:30-08:45` CT | Keep Chicago session ownership in `session_clock.py`; ORB module consumes session metadata and accumulates OR state only |
| ORB-03 | Preserve `or_width_invalid` disqualification behavior | Replay a canonical invalid-width day from legacy or operator fixtures before any refactor of persistence or response shape |
| ORB-04 | Produce all ORB phases correctly | Build a replay-first unit harness that asserts exact per-bar phase progression, not only final outcomes |
| ORB-05 | Preserve ORB config parameters exactly | Extract constants verbatim from legacy source; do not invent defaults or new semantics during the port |
| ORB-06 | Persist each ORB decision to `strategy_decisions` with correct linkage | Reuse existing `strategy_decisions` schema and add an engine-side persistence helper for ORB-only decision rows |
</phase_requirements>

## Summary

Phase 5 should be planned as a parity port, not as a greenfield strategy implementation. The current workspace has the session layer, database schema, and engine ingest path, but it does not contain the canonical ORB source (`orb_bot.py`) or any ORB test fixtures. That means the first planning question is not module naming; it is how to prevent silent behavioral invention. The safest plan is to make source acquisition and fixture capture a distinct prerequisite before coding tasks that claim `ORB-01`.

The existing stack is already sufficient for this phase. No new framework is required. The engine can stay in FastAPI, use the current Pydantic DTO pattern, and persist to the existing `strategy_decisions` table through SQLAlchemy async helpers. The main engineering decision is separation of concerns: session classification remains upstream in Phase 4, ORB evaluation becomes a pure or near-pure engine-internal module, and persistence stays in a repository helper. That keeps the ORB port testable with replay fixtures and avoids coupling strategy logic to HTTP endpoints.

Because the legacy source is absent, verification ordering matters. The plan should first obtain `orb_bot.py`, freeze the exact ORB constants and state outputs, then build replay/unit tests around those artifacts, and only then wire persistence and API integration. If implementation starts before that, Phase 5 risks producing a plausible ORB clone rather than a faithful port.

**Primary recommendation:** Split Phase 5 into at least two plans: `source + replay harness` first, `engine integration + persistence` second.

## Project Constraints (from CLAUDE.md)

None - `CLAUDE.md` is not present in the repo root.

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Python | 3.12 runtime in [`pyproject.toml`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\pyproject.toml) and [`services/engine/Dockerfile`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\Dockerfile) | Engine runtime | Already established by the repo and container image; no phase-specific reason to change it |
| FastAPI | 0.135.2 in [`services/engine/requirements.txt`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\requirements.txt) | Engine HTTP surface | Existing engine service already uses it; Phase 5 should extend the current service, not introduce another app framework |
| pydantic-settings | 2.13.1 in [`services/engine/requirements.txt`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\requirements.txt) | Config loading | Existing settings pattern is already in place and adequate for ORB config surfacing |
| SQLAlchemy asyncio | 2.0.48 in [`services/engine/requirements.txt`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\requirements.txt) | Decision persistence | Existing async persistence layer already uses `create_async_engine` and `async_sessionmaker` |
| asyncpg | 0.31.0 in [`services/engine/requirements.txt`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\requirements.txt) | PostgreSQL driver | Already selected for engine async DB access |
| PostgreSQL | 16 via [`docker-compose.yml`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\docker-compose.yml) | Audit storage | Existing schema already includes `strategy_decisions`; no new datastore is needed |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pytest | 9.0.2 installed locally; configured in [`pyproject.toml`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\pyproject.toml) | Unit and smoke verification | Use for replay-phase assertions and per-bar persistence checks |
| httpx | 0.28.1 in current test stack | Smoke tests against running services | Use only for stack-level engine ingress verification after ORB unit parity is proven |
| Alembic | 1.18.4 in [`services/migrations/requirements.txt`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\migrations\requirements.txt) | Schema migration tool | Use only if Phase 5 discovers a truly missing persistence contract; current evidence suggests no schema change is required |
| `decimal.Decimal` | stdlib | Price/config precision | Use for ORB config and payload values; do not downcast to float in the strategy path |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Porting `OrbEngine.on_bar()` as a governed unit | Reimplement ORB from requirements and acceptance prose | Faster to start, but high drift risk and impossible to certify as faithful without the source |
| Engine-internal ORB module | Separate ORB microservice | Adds network/state serialization complexity for no benefit in this phase |
| Existing `strategy_decisions` JSONB payload | New ORB-specific tables | More schema work and migration risk without evidence that the current table is insufficient |

**Installation:**
```bash
py -m pip install fastapi pydantic-settings "sqlalchemy[asyncio]" asyncpg pytest httpx
```

**Version verification:** Repo pins and local installs were confirmed from `requirements.txt`, `pyproject.toml`, and `py -m pip show`. External release-history checks via PyPI search were partially inconsistent/stale, so package-currency confidence is lower than the rest of this document. For planning, keep the repo-pinned versions unless Phase 5 encounters a specific bug blocked by a package upgrade.

## Architecture Patterns

### Recommended Project Structure

```text
services/engine/app/
+-- main.py                 # FastAPI ingress remains thin
+-- session_clock.py        # Existing Chicago session classification
+-- orb_config.py           # Typed ORB constants copied from legacy source
+-- orb_engine.py           # Ported ORB evaluator / state transition logic
+-- orb_schemas.py          # ORB decision DTOs and payload contract
+-- orb_repository.py       # Persist ORB rows into strategy_decisions
+-- repository.py           # Existing session snapshot helper
+-- schemas.py              # Existing engine ingress/session DTOs
```

### Pattern 1: Thin HTTP endpoint, strategy logic outside `main.py`

**What:** Keep `/ingest` as orchestration only: classify session, load ORB evaluator state, run the ORB evaluator, persist the resulting decision, return a minimal response.

**When to use:** Always in this phase. HTTP wiring is not the hard part; preserving legacy ORB transitions is.

**Example:**
```python
# Source: existing engine pattern in services/engine/app/main.py
classification = classify_session(payload.ts)
persisted_snapshot = await persist_session_snapshot(
    settings.database_url,
    payload.raw_bar_id,
    classification,
)
orb_decision = orb_engine.on_bar(payload, classification, state)
await persist_orb_decision(
    settings.database_url,
    market_bar_id=payload.raw_bar_id,
    session_snapshot_id=persisted_snapshot.session_snapshot_id,
    decision=orb_decision,
)
```

### Pattern 2: ORB owns strategy state, Phase 4 owns session state

**What:** `session_clock.py` stays the only authority for Chicago time windows. The ORB module should consume `SessionClassification` instead of recomputing its own local time or OR-window booleans.

**When to use:** For every ORB bar evaluation.

**Why:** Recomputing session windows inside ORB is a second source of truth and a likely drift vector.

### Pattern 3: Replay-first verification before integration

**What:** Build a unit harness that feeds canonical bar sequences into the ported ORB evaluator and asserts exact phase outputs, OR high/low values, and disqualification behavior before persisting or exposing anything over HTTP.

**When to use:** Immediately after source acquisition and before repository/main wiring.

**Example:**
```python
# Source: recommended test shape for Phase 5
decisions = [engine.on_bar(bar, session) for bar, session in replay_day]
assert [d.phase for d in decisions] == expected_phases
assert decisions[14].phase == "or_width_invalid"
assert decisions[14].fired is False
```

### Pattern 4: Persist every ORB review as an audit row

**What:** Treat `strategy_decisions` as the first-class audit record for ORB, not only for actionable signals. Persist non-fired phases like `building_or`, `or_not_ready`, and `or_width_invalid`.

**When to use:** For every bar Phase 5 claims to evaluate.

**Why:** ORB-04 and ORB-06 require observability of suppressed/non-actionable states, not only breakouts.

### Anti-Patterns to Avoid

- **Rebuilding ORB from memory:** Requirements and acceptance docs are too coarse to reconstruct `OrbEngine.on_bar()` safely.
- **Mixing session logic into ORB config/state:** Chicago window logic is already proven in Phase 4; duplicating it inside ORB invites inconsistency.
- **Persisting only fired setups:** That would fail the audit intent and hide disqualification/building transitions.
- **Using float math for price thresholds:** A price-state machine with width checks and RR gating should stay on `Decimal` or legacy-equivalent arithmetic.
- **Inventing env defaults for ORB constants before reading legacy source:** That silently changes behavior and undermines ORB-05.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Faithful ORB strategy behavior | New ORB logic inferred from docs/tests | Direct port of `orb_bot.py` `OrbEngine.on_bar()` | Acceptance docs do not encode all transition details or constant semantics |
| Session window calculation inside ORB | Second timezone/window classifier | Existing [`session_clock.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\app\session_clock.py) output | Session logic is already proven in Phase 4 |
| ORB-only persistence schema | New ORB tables or ad hoc files | Existing `strategy_decisions` JSONB contract | Current schema already supports strategy name, phase, fired flag, payload, and FK linkage |
| Ad hoc parity checking by final outcome only | "One invalid day" manual spot checks | Replay harness with per-bar expected phases | Drift often appears in intermediate states, not just final fire/no-fire outcomes |

**Key insight:** The dangerous custom work in this phase is not library code; it is behavioral inference. The plan should minimize inference and maximize direct legacy extraction.

## Common Pitfalls

### Pitfall 1: Starting implementation before obtaining `orb_bot.py`

**What goes wrong:** The team builds an ORB engine that looks reasonable but is not traceable to the canonical source.

**Why it happens:** The surrounding architecture is ready, so it is tempting to "fill in" ORB behavior from requirements prose.

**How to avoid:** Make source receipt, code read, and constant extraction explicit prerequisite tasks before any implementation tasks that claim ORB parity.

**Warning signs:** No task artifact includes copied constants, transition notes, or fixture outputs from the actual legacy source.

### Pitfall 2: Wrong verification order

**What goes wrong:** Smoke or DB tests pass while the core ORB transition logic is still wrong.

**Why it happens:** Integration tests are easier to write first because the engine service already exists.

**How to avoid:** Order verification as `legacy source -> replay/unit parity -> persistence tests -> stack smoke`.

**Warning signs:** A stack test can prove rows exist, but there is no per-bar expected-phase fixture.

### Pitfall 3: Losing non-actionable ORB states in persistence

**What goes wrong:** `strategy_decisions` stores only fired setups, so `building_or`, `or_not_ready`, and `or_width_invalid` vanish from the audit trail.

**Why it happens:** Developers treat decisions as synonymous with alerts.

**How to avoid:** Persist one ORB decision row for every ORB evaluation event the phase claims to support.

**Warning signs:** Queries only ever show breakout/watch states and never show OR construction or invalidation.

### Pitfall 4: Float drift in width and RR checks

**What goes wrong:** Width bounds or RR gates flip around threshold edges.

**Why it happens:** JSON payloads or convenience helpers convert `Decimal` values into `float`.

**How to avoid:** Keep price/config arithmetic on `Decimal` or the exact legacy numeric behavior, and serialize only at the DB/API boundary.

**Warning signs:** A fixture day near `OR_MIN_POINTS` or `OR_MAX_POINTS` behaves inconsistently across runs.

### Pitfall 5: Ambiguous off-hours decision ownership

**What goes wrong:** The plan does not clarify whether off-hours bars should still produce an ORB `outside_trade_window` row in `strategy_decisions`.

**Why it happens:** Phase 4 already persists session suppression, while ORB-04 also names `outside_trade_window` as an ORB phase.

**How to avoid:** Resolve this at planning time and encode it in tests. My recommendation is to persist the ORB phase for full replay/audit coverage unless the operator explicitly wants session-only suppression outside eligible bars.

**Warning signs:** Requirements, context, and tests disagree on whether off-hours bars should have ORB rows.

## Code Examples

Verified or repo-aligned patterns to follow:

### Async repository helper
```python
# Source: SQLAlchemy asyncio docs + existing repository.py pattern
engine = create_async_engine(database_url)
session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async with session_factory() as session:
    row = StrategyDecision(
        strategy_name="ORB",
        phase=decision.phase,
        fired=decision.fired,
        decision_json=decision.payload,
        session_snapshot_id=session_snapshot_id,
        market_bar_id=market_bar_id,
        created_at=decision.created_at,
    )
    session.add(row)
    await session.commit()
```

### Replay-style unit assertion
```python
# Source: recommended Phase 5 verification shape
def test_or_width_invalid_day_replays_like_legacy():
    engine = OrbEngine(config=LEGACY_CONFIG)
    phases = []

    for bar, session in invalid_width_fixture():
        decision = engine.on_bar(bar, session)
        phases.append(decision.phase)

    assert "building_or" in phases
    assert "or_width_invalid" in phases
    assert phases[-1] == "or_width_invalid"
```

### Config extraction boundary
```python
# Source: repo settings pattern in services/engine/app/config.py
class OrbConfig(BaseModel):
    or_min_points: Decimal
    or_max_points: Decimal
    retest_tolerance_points: Decimal
    max_breakout_candle_points: Decimal
    min_rr: Decimal
    retest_max_bars: int
    min_actionable_grade: str
    max_alerts_per_day: int
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Monolithic runtime ORB logic inside legacy bot | ORB evaluator as an engine-internal module with the same behavior | Current rebuild architecture | Cleaner service boundary without changing governed logic |
| JSONL-style audit in legacy runtime | Structured `strategy_decisions` rows in PostgreSQL | Rebuild design | Easier replay, querying, and foreign-key audit linkage |
| Implicit ORB constants hidden in legacy source | Explicit typed config object populated from legacy constants | Recommended for Phase 5 | Makes parity review and test fixtures inspectable |

**Deprecated/outdated:**
- Reimplementing ORB from requirements prose: rejected for this phase because it cannot support a "no behavioral change" claim.

## Open Questions

1. **What exact artifacts will the operator provide beyond `orb_bot.py`?**
   - What we know: `orb_bot.py` itself is not in the workspace and is a prerequisite.
   - What's unclear: whether the operator can also provide known-good replay days, logs, or output snapshots.
   - Recommendation: Ask for `orb_bot.py` plus at least one OR-building day and one `or_width_invalid` day fixture/output pair.

2. **Should off-hours bars persist an ORB `outside_trade_window` decision row, or stay session-only?**
   - What we know: ORB-04 names `outside_trade_window` as an ORB phase, but the phase context also frames Phase 4 session handling as the upstream owner of off-hours suppression.
   - What's unclear: whether Phase 5 should emit ORB rows for every processed bar or only eligible-session bars.
   - Recommendation: Resolve before planning. Default to persisting ORB rows for full replayability.

3. **What exact payload shape belongs in `decision_json` for ORB?**
   - What we know: The table supports JSONB and foreign keys already.
   - What's unclear: which legacy fields are necessary to reconstruct OR range, breakout direction, width, retest counters, and non-fired reasons.
   - Recommendation: Derive payload fields from the legacy source and ensure tests assert at least the fields needed for replay/debug, not only `phase` and `fired`.

4. **There is a cross-document routing contradiction for later phases.**
   - What we know: `BEHAVIORAL_INVARIANTS.md` says CRT requires same-day ORB disqualification, while `.planning/PROJECT.md` still says parallel evaluation during the eligible window.
   - What's unclear: which rule is authoritative for Phase 6 routing.
   - Recommendation: Ignore it for Phase 5 implementation, but force reconciliation before Phase 6 planning starts.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Operator-supplied `orb_bot.py` | Faithful ORB port, config extraction, replay parity | No | -- | None |
| Python launcher (`py`) | Local unit tests | Yes | 3.10 host runtime | Use container runtime for final parity if host/runtime mismatch matters |
| Python `python` command | Generic shell examples | No | -- | Use `py` on host |
| pytest | Unit validation | Yes | 9.0.2 | -- |
| Docker CLI | Smoke tests / compose stack | Yes | 29.3.0 | -- |
| Docker daemon access | Smoke tests / compose stack | No from current shell | -- | Unit tests only until daemon access is available |
| PostgreSQL service via Compose | Stack verification | Unknown from current shell | 16 in compose spec | Unit tests and mocked repository tests |

**Missing dependencies with no fallback:**
- Canonical ORB source file `orb_bot.py`

**Missing dependencies with fallback:**
- Docker daemon access from the current shell; unit tests can proceed, but smoke verification cannot
- Host `python` command; use `py`

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 |
| Config file | [`pyproject.toml`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\pyproject.toml) |
| Quick run command | `py -m pytest tests/unit/test_orb_engine.py tests/unit/test_orb_persistence.py -q` |
| Full suite command | `py -m pytest tests/unit tests/smoke/test_engine_orb_stack.py -q` |

### Phase Requirements -> Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| ORB-01 | Legacy ORB logic matches canonical source on replay | unit | `py -m pytest tests/unit/test_orb_engine.py::test_replay_matches_legacy -q` | No - Wave 0 |
| ORB-02 | OR build phase accumulates OR high/low across `08:30-08:44` CT | unit | `py -m pytest tests/unit/test_orb_engine.py::test_building_or_accumulates_range -q` | No - Wave 0 |
| ORB-03 | Invalid OR width yields `or_width_invalid` without breakout | unit | `py -m pytest tests/unit/test_orb_engine.py::test_or_width_invalid_day -q` | No - Wave 0 |
| ORB-04 | All expected ORB phases appear across replay coverage | unit | `py -m pytest tests/unit/test_orb_engine.py::test_all_phases_are_observable -q` | No - Wave 0 |
| ORB-05 | Legacy ORB constants are preserved exactly | unit | `py -m pytest tests/unit/test_orb_config.py -q` | No - Wave 0 |
| ORB-06 | ORB decisions persist with correct FK linkage and payload | unit + smoke | `py -m pytest tests/unit/test_orb_persistence.py tests/smoke/test_engine_orb_stack.py -q` | No - Wave 0 |

### Sampling Rate

- **Per task commit:** `py -m pytest tests/unit/test_orb_engine.py tests/unit/test_orb_persistence.py -q`
- **Per wave merge:** `py -m pytest tests/unit -q`
- **Phase gate:** Unit parity green plus ORB smoke test green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] [`tests/unit/test_orb_engine.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\tests\unit\test_orb_engine.py) - per-bar replay parity and ORB phase coverage
- [ ] [`tests/unit/test_orb_config.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\tests\unit\test_orb_config.py) - constant extraction and config preservation
- [ ] [`tests/unit/test_orb_persistence.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\tests\unit\test_orb_persistence.py) - repository contract for `strategy_decisions`
- [ ] [`tests/smoke/test_engine_orb_stack.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\tests\smoke\test_engine_orb_stack.py) - running-stack verification
- [ ] Legacy fixture acquisition - canonical ORB source and at least one known-good replay day

## Sources

### Primary (HIGH confidence)

- [`05-CONTEXT.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\.planning\phases\05-orb-engine\05-CONTEXT.md) - phase boundary, locked decisions, and explicit missing-source constraint
- [`REQUIREMENTS.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\.planning\REQUIREMENTS.md) - ORB-01 through ORB-06 contract
- [`STATE.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\.planning\STATE.md) - current milestone position and known Phase 5 concern
- [`BEHAVIORAL_INVARIANTS.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\gsd_handoff\BEHAVIORAL_INVARIANTS.md) - governed behavioral constraints
- [`CURRENT_PROVEN_BEHAVIOR.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\gsd_handoff\CURRENT_PROVEN_BEHAVIOR.md) - proven ORB runtime behavior and ORB->CRT handoff example
- [`ACCEPTANCE_TEST_CASES.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\gsd_handoff\ACCEPTANCE_TEST_CASES.md) - acceptance focus B1-B2 and phase observability goals
- [`PDS.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\gsd_handoff\PDS.md) - product-level governed behavior
- [`TDS.md`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\gsd_handoff\TDS.md) - target architecture and audit contracts
- [`services/engine/app/main.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\app\main.py) - current engine ingress pattern
- [`services/engine/app/session_clock.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\app\session_clock.py) - established session ownership
- [`services/engine/app/repository.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\engine\app\repository.py) - existing async repository pattern
- [`services/shared/db/models.py`](C:\Users\pbloc\OneDrive\Documents\Projects\ORB-CRT 3.0\services\shared\db\models.py) - existing `strategy_decisions` schema

### Secondary (MEDIUM confidence)

- https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html - `async_sessionmaker` and async persistence pattern
- https://fastapi.tiangolo.com/tutorial/body/ - existing request/DTO pattern aligns with current FastAPI usage
- https://docs.pydantic.dev/latest/concepts/pydantic_settings/ - settings/config pattern relevant to ORB constants if surfaced through config

### Tertiary (LOW confidence)

- https://pypi.org/project/sqlalchemy/ - release-history checks for package currency were partially stale/inconsistent relative to repo pins
- https://pypi.org/project/httpx/ - used only to sanity-check current package era, not to drive architecture

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH - phase reuses the existing repo stack; no new framework choice is required
- Architecture: MEDIUM - local engine boundaries are clear, but the canonical ORB source is missing
- Pitfalls: HIGH - major failure modes are directly supported by project constraints and acceptance documents

**Research date:** 2026-03-24
**Valid until:** 2026-03-31
