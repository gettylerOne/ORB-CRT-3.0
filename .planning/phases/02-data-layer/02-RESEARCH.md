# Phase 2: Data Layer - Research

**Researched:** 2026-03-24
**Domain:** PostgreSQL schema foundation, Alembic migration structure, SQLAlchemy timestamp/constraint patterns
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INFRA-02 | PostgreSQL database with Alembic migrations run as an init-container - full schema from day one, no startup-embedded migrations | Alembic scaffold already exists; this phase fills `versions/` with a reversible schema migration and any supporting metadata |

</phase_requirements>

---

## Summary

Phase 2 should add the full first-pass schema in the narrowest possible way: one declarative metadata definition and one Alembic migration that creates all required tables, uses timezone-aware timestamps, and enforces the alert dedupe constraint at the database layer. The value of this phase is structural persistence, not application behavior.

The safest approach is:
- define the schema once in shared metadata
- point Alembic at that metadata
- generate or hand-author a single initial migration
- verify upgrade and downgrade on a fresh database

This keeps the runtime scaffold unchanged while proving the database layer is ready for later ingestion, session, routing, and delivery work.

---

## Recommended Schema Outcomes

- `market_bars` exists for normalized input bars
- `session_snapshots` exists for per-bar session state
- `strategy_decisions` exists for ORB/CRT review records
- `routing_outcomes` exists for precedence and surfacing outcomes
- `alert_events` exists for surfaced alerts with dedupe enforcement
- `alert_delivery_attempts` exists for downstream delivery lifecycle records
- all timestamp columns are `TIMESTAMPTZ`
- `alert_events` has UNIQUE `(setup_id, alert_type, strategy)`

---

## Risks To Avoid

- embedding strategy decisions in schema defaults or triggers
- using naive timestamps
- postponing dedupe enforcement to application code
- creating non-reversible migrations
- splitting the first schema across unnecessary migrations before any live data exists

---

## Validation Targets

- `alembic upgrade head` creates all required tables on a fresh DB
- `alembic downgrade base` succeeds cleanly
- `\\dt` or equivalent confirms the required tables exist
- table definitions show timezone-aware timestamp types
- unique constraint exists on `alert_events`

---

## Sources

- `gsd_handoff/TDS.md`
- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- existing Alembic scaffold in `services/migrations/alembic/`

---

*Phase: 02-data-layer*
*Research date: 2026-03-24*
