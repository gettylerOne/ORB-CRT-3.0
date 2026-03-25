# Phase 2: Data Layer - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Database schema only: define the PostgreSQL tables, constraints, and indexes required by the rebuild and wire them through Alembic migrations. This phase is about persistent structure, not runtime business behavior.

In scope:
- SQLAlchemy metadata/models needed to generate the schema
- Alembic migration(s) that create the Phase 2 tables
- Constraint/index choices required by `INFRA-02`
- Reversible upgrade/downgrade support

Out of scope:
- webhook ingestion routes
- session logic
- ORB logic
- CRT logic
- routing behavior
- Telegram delivery behavior
- any strategy sequencing or alert semantics

</domain>

<decisions>
## Implementation Decisions

### Locked Decisions

- Use PostgreSQL + Alembic from day one; no startup-embedded migrations
- Schema must include the tables named in the roadmap success criteria:
  - `market_bars`
  - `session_snapshots`
  - `strategy_decisions`
  - `routing_outcomes`
  - `alert_events`
  - `alert_delivery_attempts`
- `alert_events` must enforce structural dedupe with a DB UNIQUE constraint on `(setup_id, alert_type, strategy)`
- All timestamp columns must use `TIMESTAMPTZ`
- Migrations must be reversible with `alembic downgrade base`

### Claude's Discretion

- SQLAlchemy declarative layout and file organization
- exact column names beyond the required contract fields already captured in TDS
- index names and migration file naming

</decisions>

<canonical_refs>
## Canonical References

- `gsd_handoff/BEHAVIORAL_INVARIANTS.md`
- `gsd_handoff/TDS.md`
- `gsd_handoff/PDS.md`
- `gsd_handoff/ACCEPTANCE_TEST_CASES.md`
- `.planning/REQUIREMENTS.md`
- `.planning/ROADMAP.md`
- `.planning/phases/01-infrastructure-scaffold/01-01-SUMMARY.md`
- `.planning/phases/01-infrastructure-scaffold/01-02-SUMMARY.md`

</canonical_refs>

<code_context>
## Existing Code Insights

- Alembic is already scaffolded under `services/migrations/alembic/`
- The migrations init-container is already wired in `docker-compose.yml`
- No schema files exist yet; `services/migrations/alembic/versions/` is still effectively empty
- The app services already validate config and can wait on migrations before startup

</code_context>

<specifics>
## Specific Ideas

- Prefer a single initial migration that creates the full Phase 2 schema cleanly
- Keep the schema neutral and audit-friendly; do not smuggle strategy rules into the DB layer
- Add only the constraints needed to prove `INFRA-02` now
- If application models are introduced, they should live in a shared schema package rather than inside strategy-specific modules

</specifics>

<deferred>
## Deferred Ideas

- ingestion endpoint contracts (Phase 3)
- session snapshot population logic (Phase 4)
- strategy decision persistence behavior (Phases 5-6)
- delivery attempt retry mechanics (Phase 7)

</deferred>

---

*Phase: 02-data-layer*
*Context gathered: 2026-03-24*
