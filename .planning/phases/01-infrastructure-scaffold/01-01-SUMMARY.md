---
phase: 01-infrastructure-scaffold
plan: 01
subsystem: infra
tags: [docker, docker-compose, fastapi, pydantic-settings, alembic, sqlalchemy, asyncpg, postgres, python]

# Dependency graph
requires: []
provides:
  - docker-compose.yml 6-service stack with healthcheck-gated startup ordering
  - postgres service with pg_isready healthcheck and persistent volume
  - migrations init-container using alembic upgrade head with service_completed_successfully gating
  - ingestor, engine, alerter, worker app service skeletons with /health and /ready endpoints
  - pydantic-settings fail-fast config validation at container startup
  - America/Chicago timezone wired via tzdata + TZ env var in all Dockerfiles and Compose
  - .env.example with all required env var keys (ENV_PROFILE, POSTGRES_*, DATABASE_URL, DATABASE_URL_SYNC, LOG_LEVEL)
  - .gitignore covering .env, Python, Docker, IDE, OS artifacts
affects:
  - 01-02 (Phase 1 Wave 2 if any)
  - 02-schema (Phase 2 schema migrations build on this alembic scaffold)
  - 03-ingestion (ingestor service skeleton receives Phase 3 routes)
  - all subsequent phases (docker-compose.yml and service layout are the integration surface)

# Tech tracking
tech-stack:
  added:
    - fastapi==0.135.2
    - uvicorn[standard]==0.42.0
    - pydantic-settings==2.13.1
    - sqlalchemy[asyncio]==2.0.48
    - asyncpg==0.31.0
    - alembic==1.18.4
    - psycopg2-binary==2.9.11 (migrations sync driver)
    - postgres:16 (Docker image)
    - python:3.12-slim (base image for all services)
  patterns:
    - pydantic-settings BaseSettings with required fields instantiated at module top-level for fail-fast validation
    - migrations init-container pattern with service_completed_successfully gating app services
    - /health liveness (no external deps) + /ready readiness (DB SELECT 1 ping, 503 on failure)
    - tzdata installed in Dockerfile + TZ set in both Dockerfile ENV and Compose environment
    - single .env at project root, env_file directive per service, .env.example committed

key-files:
  created:
    - docker-compose.yml
    - .env.example
    - .gitignore
    - services/migrations/Dockerfile
    - services/migrations/requirements.txt
    - services/migrations/alembic.ini
    - services/migrations/alembic/env.py
    - services/migrations/alembic/versions/.gitkeep
    - services/ingestor/Dockerfile
    - services/ingestor/requirements.txt
    - services/ingestor/app/__init__.py
    - services/ingestor/app/config.py
    - services/ingestor/app/main.py
    - services/engine/Dockerfile
    - services/engine/requirements.txt
    - services/engine/app/__init__.py
    - services/engine/app/config.py
    - services/engine/app/main.py
    - services/alerter/Dockerfile
    - services/alerter/requirements.txt
    - services/alerter/app/__init__.py
    - services/alerter/app/config.py
    - services/alerter/app/main.py
    - services/worker/Dockerfile
    - services/worker/requirements.txt
    - services/worker/app/__init__.py
    - services/worker/app/config.py
    - services/worker/app/main.py
  modified: []

key-decisions:
  - "Worker /ready returns 200 unconditionally in Phase 1 — no DB check until Phase 7 wires worker to DB-backed work"
  - "Alembic reads DATABASE_URL_SYNC from os.environ in env.py — separate sync psycopg2 URL keeps migrations service decoupled from asyncpg"
  - "postgres service includes both env_file and explicit POSTGRES_USER/PASSWORD/DB environment keys — env_file provides values, explicit keys make substitution visible to Docker healthcheck"
  - "No version: key in docker-compose.yml — deprecated in modern Compose spec"

patterns-established:
  - "Pattern: pydantic-settings Settings() instantiated at module top-level in every config.py for fail-fast startup validation"
  - "Pattern: /health liveness probe has zero external dependencies; /ready readiness probe checks DB with SELECT 1 and returns 503 on failure"
  - "Pattern: tzdata installed in every Dockerfile, TZ=America/Chicago set in both Dockerfile ENV and Compose environment block"
  - "Pattern: migrations runs as init-container with restart: on-failure, app services depend on it via service_completed_successfully"

requirements-completed: [INFRA-01, INFRA-03, INFRA-04, INFRA-05]

# Metrics
duration: 3min
completed: 2026-03-24
---

# Phase 1 Plan 01: Infrastructure Scaffold Summary

**Docker Compose 6-service stack (postgres + migrations init-container + 4 FastAPI app skeletons) with healthcheck-gated startup ordering, pydantic-settings fail-fast config validation, /health and /ready endpoints, and America/Chicago timezone wiring via tzdata**

## Performance

- **Duration:** 3 min
- **Started:** 2026-03-24T19:10:52Z
- **Completed:** 2026-03-24T19:13:56Z
- **Tasks:** 2 of 2
- **Files modified:** 28

## Accomplishments
- docker-compose.yml with correct startup ordering: postgres healthy before migrations, migrations completed before all 4 app services start
- migrations init-container wired with Alembic reading DATABASE_URL_SYNC from os.environ; empty versions/ directory in place for Phase 2 schema
- All 4 app services (ingestor, engine, alerter, worker) have Dockerfile, requirements.txt, pydantic-settings config.py with fail-fast validation, and main.py with /health + /ready FastAPI endpoints
- Worker /ready intentionally returns 200 unconditionally (no DB dependency until Phase 7)
- America/Chicago timezone wired in every Dockerfile (tzdata + ENV TZ) and reinforced in Compose environment block

## Task Commits

Each task was committed atomically:

1. **Task 1: Docker Compose stack, env config, gitignore, and migrations service** - `af746f4` (feat)
2. **Task 2: All 4 app service skeletons with config validation and health endpoints** - `e2bf32f` (feat)

**Plan metadata:** _(docs commit — see below)_

## Files Created/Modified
- `docker-compose.yml` - 6-service stack with healthcheck conditions and timezone
- `.env.example` - All required env vars with placeholder values
- `.gitignore` - Python, Docker, IDE, OS, testing artifacts; .env gitignored
- `services/migrations/Dockerfile` - python:3.12-slim + libpq-dev + tzdata + alembic upgrade head CMD
- `services/migrations/requirements.txt` - alembic, psycopg2-binary, sqlalchemy, pydantic-settings
- `services/migrations/alembic.ini` - standard Alembic config, sqlalchemy.url left empty (overridden in env.py)
- `services/migrations/alembic/env.py` - reads DATABASE_URL_SYNC from os.environ, standard offline/online migration functions
- `services/migrations/alembic/versions/.gitkeep` - preserves empty versions dir in git
- `services/{ingestor,engine,alerter,worker}/Dockerfile` - identical: python:3.12-slim + tzdata + uvicorn CMD
- `services/{ingestor,engine,alerter,worker}/requirements.txt` - fastapi, uvicorn, pydantic-settings, sqlalchemy[asyncio], asyncpg
- `services/{ingestor,engine,alerter,worker}/app/__init__.py` - empty module init files
- `services/{ingestor,engine,alerter}/app/config.py` - BaseSettings with required database_url + env_profile, Settings() at module top-level
- `services/worker/app/config.py` - identical structure
- `services/{ingestor,engine,alerter}/app/main.py` - FastAPI /health (liveness) + /ready (DB SELECT 1, 503 on failure)
- `services/worker/app/main.py` - FastAPI /health + /ready (200 unconditionally, no DB check)

## Decisions Made
- Worker /ready returns 200 unconditionally in Phase 1 — no DB-backed work until Phase 7; avoids misleading 503 when worker has nothing to check.
- Alembic uses DATABASE_URL_SYNC (psycopg2 sync driver) separate from DATABASE_URL (asyncpg async driver) — Alembic requires sync connections and cannot use asyncpg.
- postgres service includes both env_file and explicit environment block — env_file provides values, explicit keys make POSTGRES_USER/DB visible to Docker's pg_isready healthcheck variable substitution.
- No version: key in docker-compose.yml — deprecated in Compose spec, causes lint warnings in modern Docker.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

Copy `.env.example` to `.env` and update values before running `docker compose up`. The `.env` file is gitignored.

## Next Phase Readiness
- Full Docker Compose stack is in place and wirable via `docker compose up`
- Phase 2 (Schema/Migrations) can add migration files to `services/migrations/alembic/versions/` and set `target_metadata` in `env.py`
- Service skeletons in `services/{ingestor,engine,alerter,worker}/app/` are ready to receive business logic routes
- No blockers for Phase 2

---
*Phase: 01-infrastructure-scaffold*
*Completed: 2026-03-24*

## Self-Check: PASSED

All 28 files verified present on disk. Both task commits (af746f4, e2bf32f) verified in git log.
