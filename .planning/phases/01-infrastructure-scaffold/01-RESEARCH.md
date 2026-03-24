# Phase 1: Infrastructure Scaffold - Research

**Researched:** 2026-03-24
**Domain:** Docker Compose orchestration, FastAPI service skeletons, pydantic-settings config validation, PostgreSQL healthchecks, Alembic init-container wiring, timezone configuration
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
All implementation choices are delegated to Claude. The following are the recommended approaches captured for planner consistency:

- **Python framework**: FastAPI for all 4 app services (ingestor, engine, alerter, worker)
- **Service skeleton structure**: `services/{name}/` per service, each with `Dockerfile`, `requirements.txt`, `app/main.py`, `app/config.py`
- **Alembic init container pattern**: Dedicated `migrations` service in `docker-compose.yml` that runs `alembic upgrade head` and exits. App services use `depends_on: migrations: condition: service_completed_successfully`. Migrations service uses `restart: on-failure` and `depends_on: {postgres: condition: service_healthy}`
- **Env separation model**: Single `.env` file at project root (gitignored). `.env.example` committed. `ENV_PROFILE` key carries the active profile (dev/test/shadow/live). Each service reads the same `.env` via `env_file:` in docker-compose. Pydantic-settings validates required fields at startup.
- **Health endpoints**: All app services expose `GET /health` (returns `{"status": "ok"}`) and `GET /ready` (attempts DB connection, returns appropriate HTTP status). Worker returns healthy without DB check until Phase 7.
- **Timezone**: `TZ=America/Chicago` in docker-compose `environment:` for all services. Base image `python:3.12-slim`; `tzdata` installed in Dockerfile.

### Claude's Discretion
All implementation choices — see locked decisions above.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INFRA-01 | System runs as 5-service Docker Compose stack (ingestor, engine, alerter, worker, postgres) with healthchecks and `depends_on: condition: service_healthy` ordering | Docker Compose `depends_on` condition types, pg_isready healthcheck pattern, `service_completed_successfully` for migrations init container |
| INFRA-03 | All configuration loaded from `.env` files with no hardcoded secrets; pydantic-settings validation at startup; explicit env separation (dev/test/shadow/live) | pydantic-settings v2 `BaseSettings`, `model_config`, required fields with no defaults raise `ValidationError` immediately on startup |
| INFRA-04 | Liveness and readiness health endpoints on all services (`/health` liveness, `/ready` readiness with DB check) | FastAPI route patterns for `/health` and `/ready`, SQLAlchemy `SELECT 1` ping pattern |
| INFRA-05 | Dockerfile includes `tzdata` package; `TZ=America/Chicago` set via Docker Compose environment | Debian-based python:3.12-slim requires explicit `apt-get install tzdata`; `TZ` env var honored by Python `datetime` and `ZoneInfo` |
</phase_requirements>

---

## Summary

Phase 1 scaffolds the entire containerized runtime that all subsequent phases build on. The deliverable is a Docker Compose stack of 5 services with correct startup ordering (postgres healthy before any app starts, migrations complete before any app starts), config validation that fails hard at startup, timezone wired demonstrably to America/Chicago, and `/health` + `/ready` endpoints on every app service. No business logic ships in Phase 1.

The technical stack is well-understood and stable: FastAPI + pydantic-settings v2 + SQLAlchemy 2 + asyncpg + Alembic running on python:3.12-slim. All package versions are verified from PyPI as of 2026-03-24. The Docker Compose `depends_on` `condition: service_completed_successfully` feature is the correct mechanism for the migrations init-container pattern and is fully supported in current Compose versions.

The two most likely failure modes at planning time are: (1) the `tzdata` package being omitted from Dockerfiles, causing silent UTC behavior, and (2) app services not having their pydantic-settings model instantiated at module import time (only lazily), which would allow missing env vars to go undetected until first request. Both are addressed by explicit patterns in this research.

**Primary recommendation:** Build the `migrations` service as a true init container using `service_completed_successfully`, install `tzdata` in every Dockerfile and set `TZ=America/Chicago` in Compose `environment`, and instantiate the pydantic-settings `Settings` object at module top-level (not inside a function) so `ValidationError` is raised on container start.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| fastapi | 0.135.2 | HTTP framework for all 4 app services | Native async, pydantic integration, minimal boilerplate for health routes |
| uvicorn | 0.42.0 | ASGI server (run with `uvicorn app.main:app`) | Standard FastAPI server; `[standard]` extra includes watchfiles, httptools |
| pydantic-settings | 2.13.1 | Config/env validation model | BaseSettings raises ValidationError on missing required fields at import time |
| sqlalchemy | 2.0.48 | ORM + async engine for DB access and health checks | SQLAlchemy 2 async engine used for `/ready` SELECT 1 ping |
| asyncpg | 0.31.0 | PostgreSQL async driver | Required by `postgresql+asyncpg://` URL in SQLAlchemy async engine |
| psycopg2-binary | 2.9.11 | PostgreSQL sync driver for Alembic migrations | Alembic uses sync connections; psycopg2-binary is the standard migration driver |
| alembic | 1.18.4 | Database migration tool | Standard SQLAlchemy migration tool; `alembic upgrade head` in init container |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| python-dotenv | (via pydantic-settings) | `.env` file loading | Built into pydantic-settings; no separate install needed |
| pytest | latest (7.x/8.x) | Test framework | Used for smoke/integration tests in Wave validation |
| httpx | latest | Async HTTP client for tests | Required by pytest + FastAPI `TestClient` in async mode |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| asyncpg | psycopg3 | psycopg3 is modern but asyncpg is more battle-tested with SQLAlchemy async; asyncpg preferred |
| psycopg2-binary (Alembic) | asyncpg for migrations | Alembic requires sync connections; psycopg2 is the safe choice for migration service |
| FastAPI | Starlette bare | FastAPI adds routing, validation, OpenAPI with almost no overhead; no reason to use Starlette raw |

**Installation (per app service `requirements.txt`):**
```
fastapi==0.135.2
uvicorn[standard]==0.42.0
pydantic-settings==2.13.1
sqlalchemy[asyncio]==2.0.48
asyncpg==0.31.0
```

**Installation (migrations service `requirements.txt`):**
```
alembic==1.18.4
psycopg2-binary==2.9.11
sqlalchemy==2.0.48
pydantic-settings==2.13.1
```

**Version verification:** All versions confirmed from PyPI on 2026-03-24.

---

## Architecture Patterns

### Recommended Project Structure

```
services/
├── ingestor/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py        # FastAPI app, /health, /ready routes
│       └── config.py      # pydantic-settings Settings model
├── engine/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       └── config.py
├── alerter/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       └── config.py
├── worker/
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py
│       └── config.py
└── migrations/
    ├── Dockerfile
    ├── requirements.txt
    ├── alembic.ini
    └── alembic/
        ├── env.py
        └── versions/      # empty in Phase 1
docker-compose.yml
.env.example
.env                       # gitignored
```

### Pattern 1: Docker Compose Startup Ordering with Init Container

**What:** Use Docker Compose `depends_on` with `condition` types to enforce strict startup ordering: postgres healthy before migrations, migrations completed before all app services.

**When to use:** Any time a service requires another to be fully ready (not just started) before it can function.

```yaml
# Source: https://docs.docker.com/compose/how-tos/startup-order/
services:
  postgres:
    image: postgres:16
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 10s

  migrations:
    build: ./services/migrations
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
    restart: on-failure

  ingestor:
    build: ./services/ingestor
    env_file: .env
    environment:
      TZ: America/Chicago
    depends_on:
      postgres:
        condition: service_healthy
      migrations:
        condition: service_completed_successfully
```

**Key insight:** `service_completed_successfully` requires the dependency service to exit with code 0. The `migrations` service runs `alembic upgrade head` and exits — if migrations fail, app services will not start. Use `restart: on-failure` on the migrations service so transient postgres connection errors during migrations retry automatically.

### Pattern 2: pydantic-settings Startup Validation (Fail Fast)

**What:** Declare all required config fields as attributes with no default value. Instantiate `Settings()` at module top-level so missing env vars raise `ValidationError` the moment the Python process imports the module — not lazily on first request.

**When to use:** Every service's `config.py`.

```python
# Source: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # Required — no default → ValidationError if missing
    database_url: str
    env_profile: str          # dev / test / shadow / live

    # Optional with safe defaults
    log_level: str = "INFO"

# Instantiate at module top-level — fails at import, not at first request
settings = Settings()
```

**Critical:** The `Settings()` call must happen at module scope, not inside a function. If it is wrapped in a `@lru_cache` or `get_settings()` function that is never called at startup, missing vars will not be caught until the first HTTP request. Call it unconditionally at import time for Phase 1 skeleton services.

### Pattern 3: FastAPI Health Endpoints

**What:** Two routes — `/health` is a pure liveness check (no external deps), `/ready` verifies DB connectivity.

**When to use:** All 4 app services. Worker's `/ready` may skip DB check until Phase 7, but still returns 200.

```python
# Source: https://fastapi.tiangolo.com/advanced/settings/
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import settings

app = FastAPI()

@app.get("/health")
async def health():
    """Liveness: process is alive. No external deps."""
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    """Readiness: can accept traffic — DB must be reachable."""
    try:
        engine = create_async_engine(settings.database_url)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as exc:
        from fastapi import Response
        return Response(
            content='{"status": "error", "detail": "db unreachable"}',
            status_code=503,
            media_type="application/json"
        )
```

**Important:** The `/health` liveness route must never check external dependencies. A database outage should make the service unavailable (readiness fails) but NOT trigger a container restart (liveness fails). These are semantically different probes.

### Pattern 4: Dockerfile Timezone Wiring

**What:** Install `tzdata` in the Dockerfile and set `TZ` as both a Dockerfile `ENV` and a docker-compose `environment` entry.

**When to use:** Every app service and migrations Dockerfile.

```dockerfile
# Source: https://oneuptime.com/blog/post/2026-01-16-docker-container-timezone/view
FROM python:3.12-slim

# Install tzdata — required on Debian-based images for full timezone support
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*

# Set timezone in image (belt)
ENV TZ=America/Chicago

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Belt-and-suspenders:** Set `TZ=America/Chicago` in Dockerfile `ENV` AND in docker-compose `environment`. The Compose-level env var overrides the Dockerfile default at runtime, but both being present ensures the value is never lost.

### Pattern 5: Alembic Init Migrations Service

**What:** A minimal `migrations` service that runs `alembic upgrade head` and exits 0 on success.

```dockerfile
# services/migrations/Dockerfile
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libpq-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["alembic", "upgrade", "head"]
```

In Phase 1, `alembic/versions/` is empty. The `alembic upgrade head` command succeeds immediately (nothing to migrate), exits 0, and unblocks the app services. Phase 2 adds the actual schema migration file.

### Anti-Patterns to Avoid

- **Lazy settings instantiation:** Wrapping `Settings()` in a function that is only called when a route is hit means missing env vars are not caught at startup. Always instantiate at module top-level.
- **Using `depends_on` without `condition`:** Plain `depends_on: postgres` only waits for the container to start, not for PostgreSQL to be ready to accept connections. Always use `condition: service_healthy` with a postgres healthcheck.
- **Mixing sync and async DB drivers in the same service:** App services use `postgresql+asyncpg://` for async SQLAlchemy. The migrations service uses `postgresql://` (psycopg2) because Alembic is sync. Do not use asyncpg in the migrations service.
- **Hardcoding `DATABASE_URL` in source files:** All connection strings must come from `settings.database_url` which reads from `.env`. Never hardcode credentials.
- **Omitting `start_period` from postgres healthcheck:** Without `start_period`, failed health checks during postgres initialization count against the retry limit and can cause the container to be marked unhealthy prematurely.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Startup ordering | Custom wait-for scripts (wait-for-it.sh) | Docker Compose `depends_on` with `condition: service_healthy` | Compose native; wait-for-it is legacy, brittle, extra file to maintain |
| Config validation | Custom env var parser with manual checks | pydantic-settings BaseSettings | Handles type coercion, missing field errors, .env loading, nested models |
| DB readiness in `/ready` | Custom TCP socket probe | SQLAlchemy `SELECT 1` via existing engine | Proves actual query capability, not just port open |
| Env file loading | `python-dotenv` standalone | pydantic-settings built-in `env_file` | pydantic-settings v2 includes dotenv loading natively |
| Migration ordering | Application-startup migration (run Alembic inside app entrypoint) | Separate `migrations` init-container service | Init container separates concerns; failure to migrate blocks app start cleanly; no race between multiple app instances running migrations simultaneously |

**Key insight:** In Docker Compose, `condition: service_completed_successfully` was designed precisely for the init-container pattern. Using `wait-for-it.sh` or embedding `alembic upgrade head` in the app's CMD is a workaround that predates this feature and introduces race conditions when scaling.

---

## Common Pitfalls

### Pitfall 1: Silent UTC Timezone (tzdata Missing)

**What goes wrong:** `python:3.12-slim` is Debian-based but ships without `tzdata` preinstalled in many variants. Setting `TZ=America/Chicago` without installing `tzdata` may work for some Python operations but fail silently for others, or produce UTC-only output from the `date` command inside the container.

**Why it happens:** The `TZ` env var is honored by glibc only when the timezone database files are present at `/usr/share/zoneinfo/`. Without `tzdata`, those files don't exist.

**How to avoid:** Every Dockerfile must include: `RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*`

**Warning signs:** `docker exec <container> date` shows UTC when it should show CDT/CST.

### Pitfall 2: ValidationError Only Raised at First Request (Lazy Settings)

**What goes wrong:** Settings object is instantiated inside a dependency function (e.g., `Depends(get_settings)`). The container starts successfully. The first HTTP request triggers the settings load, which raises `ValidationError`. The service appears healthy but fails on first real use.

**Why it happens:** A common FastAPI pattern caches settings with `@lru_cache`. If the cached function is not called at startup, validation is deferred.

**How to avoid:** Add `settings = Settings()` at module top-level in `app/config.py`. The Uvicorn import chain will execute this at startup before accepting any connections.

**Warning signs:** Container reaches running state but first `/health` request returns 500 with a pydantic ValidationError traceback.

### Pitfall 3: Migrations Service Exits Non-Zero but App Services Start Anyway

**What goes wrong:** The `migrations` service fails (e.g., postgres not yet accepting connections despite healthcheck passing). If `restart: on-failure` is missing, the service exits 1 and never retries. The app services see `service_completed_successfully` as unfulfilled — but if Compose configuration is wrong, they may start anyway.

**Why it happens:** Forgetting `restart: on-failure` on the migrations service. Or using `restart: no` which is the default.

**How to avoid:** Always set `restart: on-failure` (not `restart: unless-stopped`) on the migrations service. Combine with `depends_on: postgres: condition: service_healthy` so the migration service only starts when postgres is ready.

**Warning signs:** App services start before migrations complete, causing FK or schema errors on first DB write.

### Pitfall 4: asyncpg Version Incompatibility with SQLAlchemy 2

**What goes wrong:** asyncpg 0.29.x had issues with `create_async_engine` in some SQLAlchemy 2.0.x versions. Pinning asyncpg too conservatively to `<0.29.0` causes pip resolution failures with current SQLAlchemy.

**Why it happens:** Rapid async ecosystem iteration in 2023-2024.

**How to avoid:** Use asyncpg 0.31.0 with SQLAlchemy 2.0.48 — this is the current verified-compatible pair (confirmed from PyPI 2026-03-24). Do not retroactively pin asyncpg to `<0.29.0`.

**Warning signs:** `pip install` resolution errors, or runtime `AttributeError` in asyncpg connection handling.

### Pitfall 5: `/ready` Returns 200 Even When DB Is Down

**What goes wrong:** The `/ready` endpoint catches `Exception` but returns `{"status": "ok"}` regardless.

**Why it happens:** Copy-paste of `/health` handler without adding the try/except and status code change.

**How to avoid:** `/ready` must return HTTP 503 (not 200) when the DB ping fails. Docker Compose healthchecks and upstreams rely on the status code, not the body.

**Warning signs:** Smoke test passes `assert response.status_code == 200` even when postgres is stopped.

---

## Code Examples

Verified patterns from official sources and PyPI-verified libraries:

### Complete docker-compose.yml Structure (Phase 1)

```yaml
# Source: https://docs.docker.com/compose/how-tos/startup-order/
# Source: https://docs.docker.com/reference/compose-file/services/
version: "3.9"

services:
  postgres:
    image: postgres:16
    env_file: .env
    environment:
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
      POSTGRES_DB: ${POSTGRES_DB}
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 5s
      timeout: 5s
      retries: 10
      start_period: 10s
    volumes:
      - postgres_data:/var/lib/postgresql/data

  migrations:
    build: ./services/migrations
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
    restart: on-failure

  ingestor:
    build: ./services/ingestor
    env_file: .env
    environment:
      TZ: America/Chicago
    depends_on:
      postgres:
        condition: service_healthy
      migrations:
        condition: service_completed_successfully
    ports:
      - "8001:8000"

  engine:
    build: ./services/engine
    env_file: .env
    environment:
      TZ: America/Chicago
    depends_on:
      postgres:
        condition: service_healthy
      migrations:
        condition: service_completed_successfully
    ports:
      - "8002:8000"

  alerter:
    build: ./services/alerter
    env_file: .env
    environment:
      TZ: America/Chicago
    depends_on:
      postgres:
        condition: service_healthy
      migrations:
        condition: service_completed_successfully
    ports:
      - "8003:8000"

  worker:
    build: ./services/worker
    env_file: .env
    environment:
      TZ: America/Chicago
    depends_on:
      migrations:
        condition: service_completed_successfully
    ports:
      - "8004:8000"

volumes:
  postgres_data:
```

### pydantic-settings Config Model

```python
# services/{name}/app/config.py
# Source: https://docs.pydantic.dev/latest/concepts/pydantic_settings/
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # Required fields — no default means ValidationError if absent
    database_url: str
    env_profile: str  # dev | test | shadow | live

    # Optional with defaults
    log_level: str = "INFO"
    service_name: str = "service"

# Top-level instantiation — raises ValidationError at container start if missing
settings = Settings()
```

### FastAPI main.py Skeleton

```python
# services/{name}/app/main.py
from fastapi import FastAPI, Response
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import settings  # triggers validation on import

app = FastAPI(title=settings.service_name)

@app.get("/health")
async def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    try:
        engine = create_async_engine(settings.database_url)
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        await engine.dispose()
        return {"status": "ok"}
    except Exception as exc:
        return Response(
            content=f'{{"status": "error", "detail": "{str(exc)}"}}',
            status_code=503,
            media_type="application/json",
        )
```

### .env.example

```bash
# .env.example — commit this; DO NOT commit .env
ENV_PROFILE=dev

POSTGRES_USER=orbcrt
POSTGRES_PASSWORD=changeme
POSTGRES_DB=orbcrt_db
DATABASE_URL=postgresql+asyncpg://orbcrt:changeme@postgres:5432/orbcrt_db

LOG_LEVEL=INFO
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `wait-for-it.sh` scripts | `depends_on: condition: service_healthy` | Docker Compose v2 (2021+) | No extra shell scripts; native ordering |
| One-shot migration in app CMD | Separate `migrations` init service with `service_completed_successfully` | Docker Compose v2 | Clean separation; blocks app start on failure |
| pydantic v1 `BaseSettings` (from `pydantic`) | pydantic-settings v2 (separate package) | pydantic v2 release (2023) | Must install `pydantic-settings` separately; different import path |
| `asyncpg <0.29.0` pin | `asyncpg 0.31.0` with SQLAlchemy 2.0.x | asyncpg 0.29+ (2024) | Remove old version pins; current versions are compatible |

**Deprecated/outdated:**
- `from pydantic import BaseSettings`: Removed in pydantic v2. Use `from pydantic_settings import BaseSettings`.
- `docker-compose` (v1 CLI): Replaced by `docker compose` (v2 plugin). Use `docker compose up` not `docker-compose up`.
- `version: "3.x"` at top of compose file: Deprecated in Compose spec (still works, just no longer required).

---

## Open Questions

1. **Worker service DB dependency**
   - What we know: Worker has no DB-backed work in Phase 1 (wired in Phase 7)
   - What's unclear: Whether worker should depend on `migrations: service_completed_successfully` in Phase 1 for consistency, or skip the postgres dependency entirely
   - Recommendation: Include `migrations: condition: service_completed_successfully` in worker's `depends_on` for consistency — establishes the pattern that every app service starts after migrations, even if worker has no current DB use. This prevents ordering surprises in later phases.

2. **Port allocation for services**
   - What we know: TDS specifies 5 services but does not enumerate external ports
   - What's unclear: Whether services expose external ports at all in dev/prod, or communicate only on the internal Docker network
   - Recommendation: Expose ports in `docker-compose.yml` for local development and testing (e.g., 8001-8004). Services communicate internally via service name DNS resolution (e.g., `http://engine:8000/evaluate`).

3. **alembic.ini DATABASE_URL sourcing**
   - What we know: Alembic needs a database URL in `env.py` to connect; hardcoding it violates INFRA-03
   - What's unclear: Whether to use `ALEMBIC_CONFIG` env var or read from pydantic-settings in `env.py`
   - Recommendation: In `alembic/env.py`, read `DATABASE_URL` from `os.environ` (or import the Settings model) and set it as the Alembic `config.set_main_option("sqlalchemy.url", ...)`. Use the sync psycopg2 URL format (replace `postgresql+asyncpg://` with `postgresql://`) for Alembic.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest (latest stable, 8.x) |
| Config file | `pytest.ini` or `pyproject.toml [tool.pytest]` — Wave 0 gap |
| Quick run command | `pytest tests/ -x -q` |
| Full suite command | `pytest tests/ -v` |

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INFRA-01 | All 5 services start and reach healthy state after `docker compose up` | smoke/integration | `pytest tests/test_startup.py -x` | Wave 0 gap |
| INFRA-01 | postgres healthcheck prevents app services from starting before DB ready | smoke | `pytest tests/test_startup.py::test_postgres_gates_apps -x` | Wave 0 gap |
| INFRA-01 | migrations service completes before any app service starts | smoke | `pytest tests/test_startup.py::test_migrations_gate_apps -x` | Wave 0 gap |
| INFRA-03 | Service fails at startup with ValidationError when required env var missing | unit | `pytest tests/test_config.py::test_missing_env_raises -x` | Wave 0 gap |
| INFRA-03 | Service starts successfully with all required env vars present | unit | `pytest tests/test_config.py::test_valid_env_loads -x` | Wave 0 gap |
| INFRA-04 | `/health` returns 200 `{"status": "ok"}` on all 4 app services | smoke | `pytest tests/test_health.py::test_health_liveness -x` | Wave 0 gap |
| INFRA-04 | `/ready` returns 200 when DB is reachable | smoke | `pytest tests/test_health.py::test_ready_db_up -x` | Wave 0 gap |
| INFRA-04 | `/ready` returns 503 when DB is unreachable | unit | `pytest tests/test_health.py::test_ready_db_down -x` | Wave 0 gap |
| INFRA-05 | `date` inside any container shows America/Chicago (CDT/CST) not UTC | smoke | `pytest tests/test_timezone.py::test_container_timezone -x` | Wave 0 gap |

### Sampling Rate

- **Per task commit:** `pytest tests/unit/ -x -q` (unit tests only, no Docker required)
- **Per wave merge:** `pytest tests/ -v` (all tests including smoke)
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/__init__.py` — package init
- [ ] `tests/unit/__init__.py` — unit test package
- [ ] `tests/test_config.py` — covers INFRA-03 (pydantic-settings validation)
- [ ] `tests/test_health.py` — covers INFRA-04 (health endpoints, DB down case uses mock)
- [ ] `tests/test_startup.py` — covers INFRA-01 and INFRA-05 (requires running Docker stack)
- [ ] `tests/test_timezone.py` — covers INFRA-05 (exec into container, check date output)
- [ ] `pytest.ini` or `pyproject.toml [tool.pytest.ini_options]` — test config
- [ ] Framework install: `pip install pytest httpx pytest-asyncio` — if not in requirements

---

## Sources

### Primary (HIGH confidence)

- https://docs.docker.com/compose/how-tos/startup-order/ — depends_on condition types, startup ordering
- https://docs.docker.com/reference/compose-file/services/ — service spec: depends_on, healthcheck, environment, env_file
- https://docs.pydantic.dev/latest/concepts/pydantic_settings/ — BaseSettings, model_config, env_file loading
- https://fastapi.tiangolo.com/advanced/settings/ — FastAPI + pydantic-settings integration
- PyPI verified versions (2026-03-24):
  - fastapi 0.135.2
  - uvicorn 0.42.0
  - pydantic-settings 2.13.1
  - sqlalchemy 2.0.48
  - asyncpg 0.31.0
  - alembic 1.18.4
  - psycopg2-binary 2.9.11

### Secondary (MEDIUM confidence)

- https://berkkaraal.com/blog/2024/09/19/setup-fastapi-project-with-async-sqlalchemy-2-alembic-postgresql-and-docker/ — Alembic + async SQLAlchemy + Docker pattern
- https://oneuptime.com/blog/post/2026-01-16-docker-container-timezone/view — tzdata Docker timezone setup
- https://last9.io/blog/docker-compose-health-checks/ — pg_isready healthcheck parameters

### Tertiary (LOW confidence)

- Medium articles on FastAPI health check patterns — general patterns verified against official FastAPI docs

---

## Metadata

**Confidence breakdown:**
- Standard stack versions: HIGH — verified from PyPI 2026-03-24
- Docker Compose patterns: HIGH — verified against official Docker docs
- pydantic-settings patterns: HIGH — verified against official Pydantic docs
- Architecture/project structure: HIGH — directly derived from locked decisions in CONTEXT.md
- Pitfalls: MEDIUM-HIGH — derived from official source review and known ecosystem issues

**Research date:** 2026-03-24
**Valid until:** 2026-06-24 (stable ecosystem; FastAPI/pydantic-settings release cadence is moderate)
