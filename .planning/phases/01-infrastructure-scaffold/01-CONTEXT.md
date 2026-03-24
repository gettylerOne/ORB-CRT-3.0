# Phase 1: Infrastructure Scaffold - Context

**Gathered:** 2026-03-24
**Status:** Ready for planning

<domain>
## Phase Boundary

Containerized runtime scaffolding: Docker Compose stack with 5 services (postgres, ingestor, engine, alerter, worker), service skeleton apps with liveness/readiness health endpoints, pydantic-settings config validation at startup, timezone wired via Docker Compose, and Alembic init container wiring in place. No business logic, no schema content (Phase 2), no ingestion routes (Phase 3). The deliverable is a correctly-starting, correctly-ordered, correctly-configured container stack.

</domain>

<decisions>
## Implementation Decisions

### Claude's Discretion
All implementation choices delegated to Claude. Recommended approach captured here for planner consistency:

- **Python framework**: FastAPI for all 4 app services (ingestor, engine, alerter, worker) — fits pydantic-settings natively, async-capable, clean health endpoint routing
- **Service skeleton structure**: `services/{name}/` per service, each with `Dockerfile`, `requirements.txt`, `app/main.py`, `app/config.py`. Flat and minimal for Phase 1 — later phases add modules as needed
- **Alembic init container pattern**: Dedicated `migrations` service in `docker-compose.yml` that runs `alembic upgrade head` and exits. App services use `depends_on: migrations: condition: service_completed_successfully`. Migrations service uses `restart: on-failure` and `depends_on: {postgres: condition: service_healthy}`
- **Env separation model**: Single `.env` file at project root (gitignored). `.env.example` committed with all required keys and placeholder values. `ENV_PROFILE` key in `.env` carries the active profile (dev/test/shadow/live). Each service reads the same `.env` via `env_file:` in docker-compose. Pydantic-settings validates required fields at startup and raises `ValidationError` for missing values
- **Health endpoints**: All app services expose `GET /health` (returns `{"status": "ok"}`) and `GET /ready` (attempts DB connection, returns `{"status": "ok"}` or `{"status": "error", "detail": "..."}` with appropriate HTTP status). In Phase 1 only ingestor, engine, alerter use DB — worker can return healthy without DB check until Phase 7 wires it
- **Timezone**: `TZ=America/Chicago` set in docker-compose `environment:` for all services. Base Python image uses `python:3.12-slim`; `tzdata` installed in Dockerfile

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Behavioral constraints
- `gsd_handoff/BEHAVIORAL_INVARIANTS.md` — 24 hard invariants; architecture may change, governed behavior may not drift
- `gsd_handoff/TDS.md` — Technical Design Specification: stack decisions, service responsibilities, data contracts, deployment shape

### Requirements
- `.planning/REQUIREMENTS.md` — INFRA-01, INFRA-03, INFRA-04, INFRA-05 are Phase 1 scope; read acceptance criteria verbatim
- `.planning/ROADMAP.md` §Phase 1 — Success criteria and phase boundary

### Reference material
- `gsd_handoff/GSD_HANDOFF_BRIEF.md` — Project handoff context
- `gsd_handoff/PDS.md` — Product Design Specification

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- No existing Python source files — greenfield build. Legacy runtime files listed in PROJECT.md are reference material only (not in this repo yet)

### Established Patterns
- None yet — this is Phase 1. Patterns set here (FastAPI, service layout, config model) become the baseline for all subsequent phases

### Integration Points
- `docker-compose.yml` is the integration surface for all 8 phases — structure established here must anticipate service additions (shadow stack in Phase 8, override files)
- `.env` / pydantic-settings config pattern set here is reused in every service in every subsequent phase

</code_context>

<specifics>
## Specific Ideas

- No specific UI/UX preferences expressed — open to standard Docker Compose patterns
- Alembic must run before any app service starts: this is a hard constraint from INFRA-01 and ROADMAP success criteria #5
- A service started without a valid `.env` file must fail at startup with a validation error, not a silent runtime failure — pydantic-settings `ValidationError` on startup satisfies this (INFRA-03)
- `date` output inside any container must show `America/Chicago` time — demonstrably testable (INFRA-05)

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 01-infrastructure-scaffold*
*Context gathered: 2026-03-24*
