# Phase 3: Ingestion Service - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

TradingView/bridge ingestion only: receive bar payloads, validate shape, normalize to the canonical contract, persist accepted bars, detect duplicates, and hand accepted bars to the engine with audit linkage. This phase stops at ingestion boundaries and must not perform session, ORB, CRT, routing, alerting, or Telegram decisions.

In scope:
- ingestor `POST` endpoint(s) for bar intake
- request payload schema validation
- canonical normalized bar contract
- bar persistence into `market_bars`
- duplicate detection / rejection
- internal HTTP handoff from ingestor to engine
- ingestion-focused unit/integration tests

Out of scope:
- session evaluation
- ORB logic
- CRT logic
- routing decisions
- alert surfacing
- Telegram behavior
- trade execution

</domain>

<decisions>
## Implementation Decisions

### Locked Decisions

- The ingestor is transport/validation/normalization only
- Closed bars only; ingestion must not admit incomplete-bar semantics
- Required bar fields are exactly:
  - `ts`
  - `open`
  - `high`
  - `low`
  - `close`
  - `vwap`
  - `major_news`
- Accepted bars must persist to `market_bars`
- Duplicate bars must be rejected and logged
- Accepted bars must be forwarded to the engine with the persisted raw-bar identifier for audit linkage

### Assumptions For Planning

- A minimal `instrument` value will be accepted via payload or normalization metadata because the Phase 2 schema requires it on `market_bars`
- TradingView source-auth mechanism is deferred unless explicitly added later; Phase 3 focuses on payload correctness and transport flow, not perimeter security design
- Engine handoff can be represented as internal HTTP to an engine endpoint stub without adding any strategy behavior

### Claude's Discretion

- endpoint path naming
- normalization helper/module layout
- duplicate detection key derivation approach, as long as it is stable and audit-friendly
- whether Phase 3 work is split into one or multiple plans

</decisions>

<canonical_refs>
## Canonical References

- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/TDS.md`
- `gsd_handoff/PDS.md`
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `.planning/REQUIREMENTS.md`
- `.planning/ROADMAP.md`
- `.planning/phases/02-data-layer/02-01-PLAN.md`

</canonical_refs>

<code_context>
## Existing Code Insights

- `services/ingestor/app/main.py` currently exposes only `/health` and `/ready`
- `services/ingestor/app/config.py` currently has only DB/env/log settings
- `services/shared/db/models.py` already defines `market_bars`
- The current schema requires `instrument`, `ts`, OHLC, `vwap`, `major_news`, and `created_at` for persisted bars
- No ingestion DTOs, repositories, or engine handoff client modules exist yet

</code_context>

<specifics>
## Specific Ideas

- Split Phase 3 into two plans:
  - Plan 03-01: payload contract + validation-only endpoint + tests
  - Plan 03-02: normalization, persistence, duplicate rejection, engine handoff
- Keep the first plan narrow so invalid-payload behavior is locked before DB/HTTP side effects are introduced
- Persist transport metadata into `ingest_metadata` rather than leaking transport concerns into strategy fields

</specifics>

<deferred>
## Deferred Ideas

- source authentication / shared secret enforcement
- session snapshot creation
- routing or alert audit records
- engine-side business processing of forwarded bars

</deferred>

---

*Phase: 03-ingestion-service*
*Context gathered: 2026-03-24*
