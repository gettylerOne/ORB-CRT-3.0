# Phase 8: Shadow-Run + Acceptance Gate - Research

**Researched:** 2026-03-24
**Domain:** Shadow deployment, behavioral comparator, DB-backed replay, pytest acceptance testing
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Shadow input mechanism**
- DB-backed replay is the primary mechanism — both legacy and new engine are fed from the same stored bar source so inputs are provably identical
- Do not introduce dual-post live webhook plumbing unless replay is insufficient to prove parity
- Replay source is the `market_bars` table (already populated by the production ingestor path)

**Comparator comparison set**
Per-bar, the comparator records:
- `strategy_selected` — which strategy was the active lane
- `orb_allowed` vs `orb_disqualified` — ORB eligibility outcome
- `crt_blocked` vs `crt_admitted` — CRT eligibility outcome
- `routing_outcome` — the final routed decision (surface / suppress / ineligible)
- `suppression_reason` — why no alert surfaced (off-hours, OR-window, trigger-not-ready, etc.)
- `alert_emission_decision` — whether an alert was surfaced (boolean + strategy)
- `first_crt_alert_timing` — specifically whether the first CRT alert appears at `crt_entry_admitted_waiting_progress` and not at any retrospective state

Non-behavioral fields (internal IDs, metadata ordering, formatting differences, non-semantic timestamps) are informational and do not contribute to the comparator verdict.

**Acceptance test execution model**
- A–F test suite must run deterministically from fixtures or DB-backed replay
- Live stack is not required for A–F tests to pass — "pass" means parity on known identical inputs
- Tests must be automated pytest tests (not manual verification steps)
- Each test maps to a named scenario (A1, A2, B1, B2, C1–C5, D1–D3, E1–E3, F1–F5) from `gsd_handoff/ACCEPTANCE_TEST_CASES.md`

**Parity verdict design**
- PASS = zero critical divergences across a representative session replay
- Critical divergences: ORB-first/CRT-secondary behavior broken, parallel ORB/CRT eligibility violated, governed ORB disqualification gating changed, alert fire/suppress decision changed, first CRT alert timing changed
- Non-critical divergences: formatting differences, metadata ordering, internal ID differences, non-semantic timestamp differences
- Parity script: standalone runnable CLI command, not embedded in pytest

**Locked constraints (carried from prior phases)**
- Shadow alerter must NOT send Telegram messages — enforced at service level (ENV or config flag, not trust)
- ORB-first, CRT-secondary, no blending — unchanged
- CRT first alert only at `crt_entry_admitted_waiting_progress` — unchanged
- Parallel evaluation model during `eligible_trade_window` — operator-confirmed; legacy `strategy_router.py` is the comparator target

### Claude's Discretion

*(No Claude's discretion items specified in CONTEXT.md — all implementation decisions are locked or clear from context)*

### Deferred Ideas (OUT OF SCOPE)

- Dual-post live webhook plumbing — only if DB-backed replay proves insufficient
- Prometheus metrics or structured metrics endpoint — v2 requirement (OBS-04), out of scope for Phase 8
- Morning-test snapshot endpoint — v2 (OBS-02), deferred
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| SHADOW-01 | Shadow-run mode runs new engine service alongside legacy bot on the same bar inputs — driven by `docker-compose.shadow.yml` override | Docker Compose override pattern; shadow engine + shadow alerter services with different ENV profiles; shared `market_bars` table as replay source |
| SHADOW-02 | Per-bar comparison of routing outcomes and suppression reasons (not just alert counts) — logged to shadow comparison table or structured log | New `shadow_comparisons` table (additive Alembic migration); comparator module reads from `routing_outcomes` or ingest response; writes MATCH/DIVERGE per bar |
| SHADOW-03 | Acceptance test suite covers all A–F test cases from `ACCEPTANCE_TEST_CASES.md` as runnable tests (pytest or equivalent) | pytest is already the project test framework; `asyncio_mode = "auto"` configured; existing test patterns (unit + smoke) established; fixture-based replay approach matches existing unit test style |
| SHADOW-04 | Automated cutover parity gate: zero critical divergences in routing outcomes required before cutover is allowed | Standalone CLI parity verdict script queries `shadow_comparisons` table; outputs `PASS` / `FAIL` with structured divergence report; separates critical vs non-critical by field set |
</phase_requirements>

---

## Summary

Phase 8 is purely a verification and gate phase — no new business logic is added. It proves that the new engine (already built in Phases 1–7) reproduces the legacy bot's behavioral decisions on identical inputs before cutover is approved.

The core deliverables are: (1) a `docker-compose.shadow.yml` override that runs shadow-engine and shadow-alerter services alongside the production stack using different ENV profiles, (2) a `shadow_comparisons` table and comparator module that records MATCH/DIVERGE per bar for the governed comparison field set, (3) a full A–F acceptance test suite as pytest tests running deterministically from fixtures, and (4) a standalone CLI parity verdict script that queries `shadow_comparisons` and outputs PASS when zero critical divergences exist.

The project has a mature test infrastructure (pytest, pytest-asyncio, httpx, unit + smoke tiers) and all production code paths are already exercised. Phase 8 adds a thin layer over what exists: an additive DB migration, a Docker Compose override, a comparator, a test file covering A1–F5, and a parity script.

**Primary recommendation:** Build the comparator as a pure Python module that takes two `RouterDecision`-equivalent result dicts (from the production `/ingest` response) and emits a structured `ShadowComparison` record. Run the A–F acceptance tests as unit-tier pytest (fixture-based, no live Docker required). Make the parity script a `python -m scripts.parity_verdict` CLI that reads from the DB.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| pytest | already in project (pyproject.toml) | Test runner for A–F acceptance suite | Project-established test framework |
| pytest-asyncio | already in project | Async test support | Already configured with `asyncio_mode = "auto"` |
| httpx | already in project | HTTP client for smoke-tier tests against live stack | Already used in all smoke tests |
| SQLAlchemy (async) | already in project | Shadow comparisons persistence | Matches all service persistence patterns |
| pydantic-settings | already in project | Shadow service ENV config | Pattern used by all services |
| Docker Compose override | v2 file format (matches existing) | `docker-compose.shadow.yml` | Matches existing `docker-compose.yml` file format |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| asyncpg | already in project | Async PostgreSQL driver | Used by all services, parity script needs DB access |
| argparse (stdlib) | stdlib | CLI argument parsing for parity script | No external dep needed for simple CLI |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Fixture-based unit tests for A–F | Live-stack smoke tests | Fixture-based is faster, deterministic, runs without Docker — preferred for acceptance gate |
| Separate shadow DB | Shared DB with `is_shadow` flag on comparisons table | Shared DB with shadow table is simpler — no second Postgres needed |
| pytest CLI parity runner | Standalone Python script | CONTEXT.md explicitly requires standalone CLI for operator use — pytest is for A–F suite |

**Installation:** No new packages required — all dependencies already in `pyproject.toml`.

---

## Architecture Patterns

### Recommended Project Structure

```
services/engine/app/
├── shadow_comparator.py     # Pure comparator logic — takes two result dicts, returns ShadowComparison
services/shared/db/
├── models.py                # Add ShadowComparison model (additive)
services/migrations/alembic/versions/
├── YYYY_MM_DD_HHMM-0004_phase_8_shadow_comparisons.py   # New migration
scripts/
├── parity_verdict.py        # Standalone CLI: queries shadow_comparisons, outputs PASS/FAIL
├── replay_shadow.py         # DB-backed replay runner: feeds market_bars to shadow engine
docker-compose.shadow.yml    # Override: shadow-engine + shadow-alerter services
tests/unit/
├── test_shadow_comparator.py   # Unit tests for comparator logic (critical vs non-critical field logic)
tests/unit/
├── test_acceptance_a_session.py   # A1–A3: session/off-hours acceptance tests
├── test_acceptance_b_orb.py       # B1–B3: ORB routing acceptance tests
├── test_acceptance_c_crt.py       # C1–C5: CRT progression acceptance tests
├── test_acceptance_d_payload.py   # D1–D3: Alert payload contract tests
├── test_acceptance_e_persistence.py  # E1–E3: Persistence and audit tests
├── test_acceptance_f_parity.py    # F1–F5: Shadow parity tests (fixture-based)
```

**Alternative:** All A–F tests in a single `tests/unit/test_acceptance_suite.py` grouped by class — simpler to locate, sufficient for this scale.

### Pattern 1: Docker Compose Override for Shadow Services

**What:** `docker-compose.shadow.yml` adds `shadow-engine` and `shadow-alerter` services that reuse the same Docker images as `engine` and `alerter` but with different ENV values (`ENV_PROFILE=shadow`, `TELEGRAM_MODE=stub`, `SERVICE_NAME=shadow-engine`).

**When to use:** Running shadow comparison alongside production stack without rebuilding images.

**Example:**
```yaml
# docker-compose.shadow.yml
services:
  shadow-engine:
    build:
      context: .
      dockerfile: services/engine/Dockerfile
    env_file: .env
    environment:
      TZ: America/Chicago
      ENV_PROFILE: shadow
      SERVICE_NAME: shadow-engine
      ALERTER_BASE_URL: http://shadow-alerter:8000
    depends_on:
      postgres:
        condition: service_healthy
      migrations:
        condition: service_completed_successfully
    ports:
      - "8012:8000"

  shadow-alerter:
    build:
      context: .
      dockerfile: services/alerter/Dockerfile
    env_file: .env
    environment:
      TZ: America/Chicago
      ENV_PROFILE: shadow
      SERVICE_NAME: shadow-alerter
      TELEGRAM_MODE: stub   # enforced — shadow alerter never sends real Telegram messages
    depends_on:
      postgres:
        condition: service_healthy
      migrations:
        condition: service_completed_successfully
    ports:
      - "8013:8000"
```

**Invoke with:**
```bash
docker-compose -f docker-compose.yml -f docker-compose.shadow.yml up
```

### Pattern 2: DB-Backed Replay Script

**What:** A replay script queries `market_bars` in timestamp order for a given session day and POSTs each bar to the target engine's `/ingest` endpoint. Used to feed both shadow-engine and production-engine from identical inputs.

**When to use:** Establishing shadow comparison baseline; running deterministic replay for acceptance tests.

**Example:**
```python
# scripts/replay_shadow.py
import asyncio
import asyncpg
import httpx

async def replay_session(db_url: str, engine_url: str, session_day: str):
    conn = await asyncpg.connect(db_url)
    rows = await conn.fetch(
        "SELECT * FROM market_bars WHERE ts::date = $1 ORDER BY ts ASC",
        session_day
    )
    async with httpx.AsyncClient() as client:
        for row in rows:
            payload = {
                "raw_bar_id": row["id"],
                "instrument": row["instrument"],
                "ts": row["ts"].isoformat(),
                "open": str(row["open"]),
                "high": str(row["high"]),
                "low": str(row["low"]),
                "close": str(row["close"]),
                "vwap": str(row["vwap"]),
                "major_news": row["major_news"],
            }
            resp = await client.post(f"{engine_url}/ingest", json=payload)
            resp.raise_for_status()
    await conn.close()
```

### Pattern 3: Shadow Comparator Module

**What:** A pure Python function that takes two engine `/ingest` response dicts (production result + shadow result for the same `raw_bar_id`) and produces a `ShadowComparison` record with MATCH/DIVERGE verdict and per-field breakdown.

**When to use:** Called by the replay script after each bar is fed to both engines; writes to `shadow_comparisons` table.

**Governed comparison fields (from CONTEXT.md):**
```python
CRITICAL_FIELDS = {
    "orb_eligible",          # bool
    "crt_eligible",          # bool
    "orb_phase",             # str — routing_outcomes.orb_phase
    "crt_phase",             # str — routing_outcomes.crt_phase
    "route_phase",           # str — routing_outcomes.route_phase
    "surfaced_strategies",   # list[str] — which strategies fired
    "suppression_reason",    # str | None — from session classification
    # CRT timing — specifically verified via crt_phase value
}

NON_CRITICAL_FIELDS = {
    "alert_id",              # internal ID differences
    "surfaced_at",           # non-semantic timestamp variance
    "decision_payload",      # formatting / metadata ordering
}
```

**Example structure:**
```python
# services/engine/app/shadow_comparator.py
from dataclasses import dataclass
from typing import Any

@dataclass
class FieldDivergence:
    field: str
    production_value: Any
    shadow_value: Any
    is_critical: bool

@dataclass
class ShadowComparison:
    raw_bar_id: int
    verdict: str          # "MATCH" or "DIVERGE"
    critical_divergences: list[FieldDivergence]
    non_critical_divergences: list[FieldDivergence]

def compare_bar_results(raw_bar_id: int, prod: dict, shadow: dict) -> ShadowComparison:
    ...
```

### Pattern 4: Acceptance Tests as Fixture-Based Unit Tests

**What:** A–F acceptance tests use hand-crafted fixtures (matching patterns in `tests/unit/test_router.py`, `test_crt_engine.py`, etc.) to drive engine components directly — no live HTTP, no Docker required.

**When to use:** All acceptance tests that verify behavioral contracts. The F-series (parity) tests can additionally run a mini in-process replay using the comparator module against known fixture bars.

**Existing test pattern to follow:**
```python
# Established pattern from tests/unit/test_router.py
import sys, os
WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if ENGINE_PATH not in sys.path:
    sys.path.insert(0, ENGINE_PATH)

from app.router import StrategyRouter
from app.session_clock import classify_session
# etc.
```

**Each test maps to named scenario ID in ACCEPTANCE_TEST_CASES.md.** Example structure:
```python
class TestA_SessionOffHours:
    """A1. Off-hours bar blocks both strategies"""
    def test_a1_off_hours_blocks_both_strategies(self):
        ...

    """A2. OR window build state blocks CRT"""
    def test_a2_or_window_blocks_crt(self):
        ...
```

### Pattern 5: Parity Verdict CLI Script

**What:** Standalone `python -m scripts.parity_verdict` (or `python scripts/parity_verdict.py`) that queries `shadow_comparisons` table, counts critical divergences, and prints `PASS` or `FAIL` to stdout with a structured report.

**When to use:** Operator runs this before approving cutover. Not embedded in pytest.

**Example:**
```python
# scripts/parity_verdict.py
import asyncio, asyncpg, sys, json

async def verdict(db_url: str, session_day: str | None = None):
    conn = await asyncpg.connect(db_url)
    where = "WHERE session_day = $1" if session_day else ""
    rows = await conn.fetch(
        f"SELECT * FROM shadow_comparisons {where} ORDER BY created_at ASC",
        *([session_day] if session_day else [])
    )
    critical = [r for r in rows if r["has_critical_divergence"]]
    if not critical:
        print("PASS")
        sys.exit(0)
    else:
        print("FAIL")
        print(json.dumps([dict(r) for r in critical], default=str, indent=2))
        sys.exit(1)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--db-url", required=True)
    parser.add_argument("--session-day", default=None)
    args = parser.parse_args()
    asyncio.run(verdict(args.db_url, args.session_day))
```

### Anti-Patterns to Avoid

- **Trust-based Telegram suppression:** Do NOT rely on shadow alerter "just not having" a Telegram token. `TELEGRAM_MODE=stub` must be set explicitly in the shadow-alerter ENV — this is a governed requirement.
- **Alert-count-only comparison:** SHADOW-02 explicitly prohibits comparing only alert counts. The comparator MUST compare routing outcome fields and suppression reasons per bar.
- **Embedding parity verdict in pytest:** The parity script must be a standalone operator-runnable CLI. Pytest tests (A–F suite) and the parity verdict script are separate deliverables.
- **Shadow writing to production tables:** Shadow engine writes comparisons to `shadow_comparisons` only. It still writes normal routing/decision records — but tagged with `ENV_PROFILE=shadow` or a separate shadow run ID so they can be distinguished.
- **Separate shadow database:** Do not create a second Postgres instance. The shared database with the additive `shadow_comparisons` table is the correct approach.
- **Re-implementing replay in the comparator:** The replay script and comparator are separate concerns. The replay script sends bars to both engines; the comparator receives two result dicts and produces a comparison record.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Async DB access in parity script | Custom connection pool | asyncpg direct connection (same as existing repositories) | Already proven pattern; no overhead needed for CLI script |
| Test data generation | Complex fixture factory | Plain Python dicts matching `EngineBarPayload` shape | Existing tests use this pattern successfully |
| Docker Compose override syntax | Custom tooling | Standard `docker-compose -f base.yml -f override.yml` | Native Compose feature; no wrappers needed |
| Critical vs non-critical classification | Regex or heuristic field matching | Hardcoded field set from CONTEXT.md (CRITICAL_FIELDS constant) | Field set is governed and small — hardcode is correct |
| Replay ordering | Complex pagination | `ORDER BY ts ASC` on `market_bars` | Simple timestamp ordering is correct; market bars arrive in time order |

---

## Common Pitfalls

### Pitfall 1: Shadow Alerter Sending Real Telegram Messages
**What goes wrong:** Shadow alerter is deployed without `TELEGRAM_MODE=stub` in its ENV, and if a real token is present in `.env`, it sends real Telegram messages during shadow comparison.
**Why it happens:** `docker-compose.shadow.yml` inherits `env_file: .env` from the base; if the alerter config falls back to real mode when `telegram_mode` is not overridden.
**How to avoid:** Set `TELEGRAM_MODE: stub` (and optionally `TELEGRAM_BOT_TOKEN: ""`) explicitly in the `shadow-alerter` environment block in `docker-compose.shadow.yml` — not just relied upon from `.env`.
**Warning signs:** Shadow alerter logs show `telegram_mode=live` at startup.

### Pitfall 2: Replay Hitting Production Ingestor Instead of Shadow Engine
**What goes wrong:** The replay script sends bars to `http://localhost:8001/bars` (production ingestor → production engine) instead of directly to shadow engine at `http://localhost:8012/ingest`.
**Why it happens:** The production ingest path goes through ingestor → engine. Shadow replay bypasses ingestor and goes directly to the engine `/ingest` endpoint to avoid double-persisting raw bars.
**How to avoid:** Replay script sends to `{shadow_engine_url}/ingest` (port 8012), not to the ingestor (port 8001). The `raw_bar_id` from the existing `market_bars` record is passed directly in the payload.
**Warning signs:** `market_bars` table grows during replay (it should not — replay reads existing rows).

### Pitfall 3: Comparison Recording Multiple Rows for the Same Bar
**What goes wrong:** If the replay script is re-run, it creates duplicate `shadow_comparisons` rows for the same `raw_bar_id`, inflating the critical divergence count.
**Why it happens:** No uniqueness constraint on `shadow_comparisons.raw_bar_id`.
**How to avoid:** Add a unique constraint on `(raw_bar_id, run_id)` or `raw_bar_id` alone if only one shadow run per bar is expected. Alternatively the parity script queries the most recent run only.
**Warning signs:** `shadow_comparisons` row count grows faster than `market_bars` count.

### Pitfall 4: Acceptance Tests Not Deterministic
**What goes wrong:** A–F tests pass on one machine but fail on another because they depend on time.time() or datetime.now() without fixture override.
**Why it happens:** Session clock uses real system time when not provided a fixed timestamp.
**How to avoid:** All acceptance test fixtures must pass explicit timestamps in CT. Follow the established pattern in `test_router.py` and `test_session_clock.py` which construct datetimes explicitly.
**Warning signs:** Tests fail near session boundaries (08:30, 08:45, 10:30 CT).

### Pitfall 5: CRT State Machine Not Reset Between Test Cases
**What goes wrong:** CRT engine instances retain state (pending setup, active trade) across test cases because `get_crt_engine()` caches instances by instrument name.
**Why it happens:** The production `get_crt_engine()` function caches engine instances per instrument to preserve intra-session state. In tests, each test case needs a fresh instance.
**How to avoid:** In acceptance tests, instantiate `CRTLiveDetector` (or equivalent production class) directly rather than through `get_crt_engine()`, or clear the cache between tests.
**Warning signs:** CRT tests that should show `no_pending_setup` instead show a state carried from a previous test.

### Pitfall 6: Parity Script Exits 0 on Empty shadow_comparisons
**What goes wrong:** If no shadow comparison data exists (replay never ran), the parity script outputs `PASS` because `critical` is an empty list.
**Why it happens:** "Zero critical divergences" is vacuously true when there are zero rows.
**How to avoid:** Parity script must assert that at least N rows exist (representing a minimum representative replay) before concluding PASS. Add a `--min-bars` guard or check `len(rows) > 0`.
**Warning signs:** Script outputs `PASS` before any replay has been executed.

---

## Code Examples

### Shadow Comparisons Model (additive to shared/db/models.py)

```python
# Source: derived from existing models.py pattern
class ShadowComparison(Base):
    __tablename__ = "shadow_comparisons"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    raw_bar_id: Mapped[int] = mapped_column(
        ForeignKey("market_bars.id", ondelete="CASCADE"),
        nullable=False,
    )
    run_id: Mapped[str] = mapped_column(String(64), nullable=False)  # identifies the replay run
    verdict: Mapped[str] = mapped_column(String(16), nullable=False)  # "MATCH" or "DIVERGE"
    has_critical_divergence: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    comparison_json: Mapped[dict] = mapped_column(JSONB, nullable=False)  # full per-field breakdown
    session_day: Mapped[object] = mapped_column(Date, nullable=False)
    created_at: Mapped[object] = mapped_column(TIMESTAMPTZ, nullable=False)

    __table_args__ = (
        UniqueConstraint("raw_bar_id", "run_id", name="uq_shadow_comparisons_bar_run"),
        Index("ix_shadow_comparisons_session_day", "session_day"),
        Index("ix_shadow_comparisons_verdict", "verdict"),
    )
```

### Alembic Migration Pattern (follows existing convention)

```python
# services/migrations/alembic/versions/2026_03_24_HHMM-0004_phase_8_shadow_comparisons.py
"""phase_8_shadow_comparisons

Revision ID: 0004
Revises: 0003
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB, TIMESTAMP

TIMESTAMPTZ = TIMESTAMP(timezone=True)

def upgrade():
    op.create_table(
        "shadow_comparisons",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("raw_bar_id", sa.Integer(), sa.ForeignKey("market_bars.id", ondelete="CASCADE"), nullable=False),
        sa.Column("run_id", sa.String(64), nullable=False),
        sa.Column("verdict", sa.String(16), nullable=False),
        sa.Column("has_critical_divergence", sa.Boolean(), nullable=False, default=False),
        sa.Column("comparison_json", JSONB(), nullable=False),
        sa.Column("session_day", sa.Date(), nullable=False),
        sa.Column("created_at", TIMESTAMPTZ, nullable=False),
    )
    op.create_unique_constraint("uq_shadow_comparisons_bar_run", "shadow_comparisons", ["raw_bar_id", "run_id"])
    op.create_index("ix_shadow_comparisons_session_day", "shadow_comparisons", ["session_day"])
    op.create_index("ix_shadow_comparisons_verdict", "shadow_comparisons", ["verdict"])

def downgrade():
    op.drop_table("shadow_comparisons")
```

### Acceptance Test Structure (fixture-based, no live stack)

```python
# tests/unit/test_acceptance_a_session.py
"""
Acceptance test group A: Session and off-hours tests
Maps to: A1, A2, A3 from gsd_handoff/ACCEPTANCE_TEST_CASES.md
"""
import sys, os
from datetime import datetime
from zoneinfo import ZoneInfo

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if ENGINE_PATH not in sys.path:
    sys.path.insert(0, ENGINE_PATH)

from app.session_clock import classify_session

CT = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")


class TestA_SessionAndOffHours:
    def test_a1_off_hours_bar_blocks_both_strategies(self):
        """A1: bar outside eligible trade window — both strategies blocked"""
        # 07:00 CT = off-hours
        ts = datetime(2026, 3, 24, 7, 0, tzinfo=CT)
        classification = classify_session(ts)
        assert classification.eligible_trade_window is False
        assert classification.in_or_window is False
        assert classification.suppression_reason is not None

    def test_a2_or_window_bar_blocks_crt(self):
        """A2: bar during 08:30-08:45 CT — ORB builds OR, CRT blocked"""
        ts = datetime(2026, 3, 24, 8, 35, tzinfo=CT)
        classification = classify_session(ts)
        assert classification.in_or_window is True
        assert classification.eligible_trade_window is False

    def test_a3_post_session_bar_produces_no_alerts(self):
        """A3: bar after 10:30 CT — both strategies blocked"""
        ts = datetime(2026, 3, 24, 11, 0, tzinfo=CT)
        classification = classify_session(ts)
        assert classification.eligible_trade_window is False
        assert classification.suppression_reason is not None
```

### Critical Field Comparator

```python
# services/engine/app/shadow_comparator.py
CRITICAL_COMPARISON_FIELDS = [
    "orb_eligible",
    "crt_eligible",
    "orb_phase",
    "crt_phase",
    "route_phase",
    "surfaced_strategies",
    "suppression_reason",
]

def compare_bar_results(
    raw_bar_id: int,
    session_day,
    run_id: str,
    prod: dict,
    shadow: dict,
) -> dict:
    """
    Compare production and shadow engine responses for one bar.
    Returns a dict suitable for ShadowComparison.comparison_json.
    """
    field_results = []
    has_critical = False
    for field in CRITICAL_COMPARISON_FIELDS:
        prod_val = prod.get(field)
        shadow_val = shadow.get(field)
        match = prod_val == shadow_val
        if not match:
            has_critical = True
        field_results.append({
            "field": field,
            "match": match,
            "production": prod_val,
            "shadow": shadow_val,
            "critical": True,
        })
    verdict = "MATCH" if not has_critical else "DIVERGE"
    return {
        "verdict": verdict,
        "has_critical_divergence": has_critical,
        "fields": field_results,
    }
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Trust-based shadow (no Telegram token = safe) | ENV-enforced stub mode (`TELEGRAM_MODE=stub`) | Established in Phase 7 | Shadow alerter can never accidentally send messages |
| Alert count comparison for parity | Per-field routing outcome comparison | CONTEXT.md decision | Detects suppression reason changes that count-only would miss |
| Live dual-post shadow | DB-backed replay from `market_bars` | CONTEXT.md decision | Deterministic, replayable, no live webhook needed |

**Deprecated/outdated:**
- Dual-post live webhook plumbing: explicitly deferred; DB-backed replay is sufficient

---

## Open Questions

1. **Legacy bot comparison — is the legacy bot running during shadow, or is it simulated via `strategy_router.py`?**
   - What we know: CONTEXT.md says "DB-backed replay" is the input mechanism. The legacy bot is not a Docker service in this stack.
   - What's unclear: "both legacy and new engine are fed from the same stored bar source" — does this mean a legacy-bot replica Docker service, or does the comparator compare new engine output against legacy reference behavior described in `strategy_router.py`?
   - Recommendation: Based on CONTEXT.md wording ("shadow engine runs this same code path" referring to `services/engine/app/router.py`), the shadow comparison is new-engine vs new-engine under shadow ENV, not new-engine vs legacy-bot process. The "legacy behavior" is encoded in the acceptance test fixtures derived from `CURRENT_PROVEN_BEHAVIOR.md`. The planner should confirm this interpretation — if a running legacy bot process is required, it adds significant complexity.

2. **run_id strategy for shadow_comparisons table**
   - What we know: Multiple replay runs should not clobber each other; the parity script needs to select a specific run.
   - What's unclear: Should run_id be a timestamp, a UUID, or a user-supplied label?
   - Recommendation: UUID4 generated at replay script startup, printed to stdout, and passed to the parity script via `--run-id` argument.

3. **Minimum bar count for PASS assertion in parity script**
   - What we know: Parity script must not vacuously pass on empty table.
   - What's unclear: What is "representative" — one session day? Multiple?
   - Recommendation: Require at least 1 row per critical scenario type (off-hours, OR-window, eligible-window) or accept a `--min-bars N` CLI argument defaulting to 10.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (already in pyproject.toml) |
| Config file | `pyproject.toml` — `[tool.pytest.ini_options]` |
| Quick run command | `pytest tests/unit/ -m "not smoke" -x` |
| Full suite command | `pytest tests/unit/ tests/smoke/ -x` (requires Docker stack) |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SHADOW-01 | `docker-compose.shadow.yml` starts shadow-engine + shadow-alerter with stub Telegram | smoke | `pytest tests/smoke/test_shadow_stack.py -m smoke -x` | Wave 0 |
| SHADOW-01 | Shadow alerter ENV has `TELEGRAM_MODE=stub` (config check) | unit | `pytest tests/unit/test_shadow_config.py -x` | Wave 0 |
| SHADOW-02 | Per-bar comparison records MATCH/DIVERGE with correct field breakdown | unit | `pytest tests/unit/test_shadow_comparator.py -x` | Wave 0 |
| SHADOW-02 | Comparator writes to `shadow_comparisons` table via persistence layer | unit | `pytest tests/unit/test_shadow_comparator.py -x` | Wave 0 |
| SHADOW-03 | A1: off-hours bar blocks both strategies | unit | `pytest tests/unit/test_acceptance_a_session.py::TestA_SessionAndOffHours::test_a1_off_hours_bar_blocks_both_strategies -x` | Wave 0 |
| SHADOW-03 | A2: OR-window bar blocks CRT | unit | `pytest tests/unit/test_acceptance_a_session.py::TestA_SessionAndOffHours::test_a2_or_window_bar_blocks_crt -x` | Wave 0 |
| SHADOW-03 | A3: post-session no alerts | unit | `pytest tests/unit/test_acceptance_a_session.py::TestA_SessionAndOffHours::test_a3_post_session_bar_produces_no_alerts -x` | Wave 0 |
| SHADOW-03 | B1–B3: ORB routing cases | unit | `pytest tests/unit/test_acceptance_b_orb.py -x` | Wave 0 |
| SHADOW-03 | C1–C5: CRT progression cases | unit | `pytest tests/unit/test_acceptance_c_crt.py -x` | Wave 0 |
| SHADOW-03 | D1–D3: Alert payload contracts | unit | `pytest tests/unit/test_acceptance_d_payload.py -x` | Wave 0 |
| SHADOW-03 | E1–E3: Persistence and audit trail | unit | `pytest tests/unit/test_acceptance_e_persistence.py -x` | Wave 0 |
| SHADOW-03 | F1–F5: Shadow parity cases (fixture-based) | unit | `pytest tests/unit/test_acceptance_f_parity.py -x` | Wave 0 |
| SHADOW-04 | Parity script outputs PASS with zero critical divergences | unit | `pytest tests/unit/test_parity_verdict.py -x` | Wave 0 |
| SHADOW-04 | Parity script outputs FAIL with critical divergences present | unit | `pytest tests/unit/test_parity_verdict.py -x` | Wave 0 |
| SHADOW-04 | Parity script guards against empty shadow_comparisons (min-bars) | unit | `pytest tests/unit/test_parity_verdict.py -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `pytest tests/unit/ -m "not smoke" -x`
- **Per wave merge:** `pytest tests/unit/ -m "not smoke" -x`
- **Phase gate:** Full unit suite green + at least one smoke validation before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/unit/test_shadow_comparator.py` — covers SHADOW-02 comparator logic
- [ ] `tests/unit/test_acceptance_a_session.py` — covers A1, A2, A3
- [ ] `tests/unit/test_acceptance_b_orb.py` — covers B1, B2, B3
- [ ] `tests/unit/test_acceptance_c_crt.py` — covers C1, C2, C3, C4, C5
- [ ] `tests/unit/test_acceptance_d_payload.py` — covers D1, D2, D3
- [ ] `tests/unit/test_acceptance_e_persistence.py` — covers E1, E2, E3
- [ ] `tests/unit/test_acceptance_f_parity.py` — covers F1, F2, F3, F4, F5
- [ ] `tests/unit/test_parity_verdict.py` — covers SHADOW-04 verdict logic
- [ ] `tests/smoke/test_shadow_stack.py` — covers SHADOW-01 Docker Compose shadow stack
- [ ] `services/engine/app/shadow_comparator.py` — comparator module
- [ ] `scripts/parity_verdict.py` — standalone CLI
- [ ] `scripts/replay_shadow.py` — DB-backed replay runner
- [ ] `docker-compose.shadow.yml` — shadow stack override
- [ ] Alembic migration `0004_phase_8_shadow_comparisons.py` — schema

---

## Sources

### Primary (HIGH confidence)

- Project codebase: `services/engine/app/router.py`, `main.py`, `config.py` — production engine ingest path directly inspected
- Project codebase: `services/alerter/app/config.py` — `telegram_mode` field confirmed; `stub` is the default
- Project codebase: `services/shared/db/models.py` — existing schema shape; additive migration pattern confirmed
- Project codebase: `docker-compose.yml` — override file structure confirmed; base file format understood
- Project codebase: `pyproject.toml` — pytest config, asyncio_mode, test dependencies confirmed
- Project codebase: `tests/unit/test_router.py`, `tests/smoke/test_engine_crt_router_stack.py` — test patterns confirmed
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md` — complete A–F scenario list confirmed
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — invariant set confirmed
- `gsd_handoff/CURRENT_PROVEN_BEHAVIOR.md` — legacy behavior baseline confirmed
- `gsd_handoff/legacy/strategy_router.py` — legacy router logic confirmed; parallel eligibility model matches new engine

### Secondary (MEDIUM confidence)

- Docker Compose override file format: standard documented feature of Docker Compose v2; `-f base -f override` syntax confirmed by general knowledge

### Tertiary (LOW confidence)

- None applicable — all findings are verified against project source

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries already in pyproject.toml; no new deps needed
- Architecture: HIGH — all patterns derived directly from existing project code; Docker Compose override is standard
- Pitfalls: HIGH — all pitfalls derived from reading actual code (alerter config, engine ingest path, CRT state machine caching)
- Test structure: HIGH — all patterns match existing tests/unit/ and tests/smoke/ conventions

**Research date:** 2026-03-24
**Valid until:** Stable — this is a fixed-scope gate phase; no fast-moving ecosystem concerns
