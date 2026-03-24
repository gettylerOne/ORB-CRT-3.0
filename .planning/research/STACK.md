# Stack Research

**Domain:** Containerized Python trading alert service — Docker Compose + PostgreSQL + structured async delivery
**Researched:** 2026-03-24
**Confidence:** HIGH (core choices verified against official sources and PyPI; Telegram delivery via isolated asyncio service confirmed as the correct split)

---

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.12 | Runtime for all services | 3.12 is the current stable LTS target; 3.13 is available but new — 3.12 has mature Docker images and full psycopg3/SQLAlchemy support. Do NOT use 3.9/3.10. |
| PostgreSQL | 16 | Primary persistence, alert lifecycle, audit log | PostgreSQL 16 is the current LTS; excellent Docker image, pg_isready healthcheck built in, LISTEN/NOTIFY available if needed for future worker signaling. |
| Docker Compose | v2 (compose plugin) | Multi-service orchestration | The `docker compose` (v2 plugin, not `docker-compose` v1) is the standard as of 2023+. Use `depends_on: condition: service_healthy` for startup ordering — this is the only correct approach for postgres → app startup sequencing. |
| psycopg | 3.3.x (`psycopg[binary,pool]`) | PostgreSQL driver | Psycopg 3.3 (Dec 2025) is the current stable release. Supports both sync `Connection` and `ConnectionPool` (no asyncio required) AND async variants. Critical for this project: the ingestor/engine run on a stdlib HTTP server (no asyncio) — psycopg3 sync `ConnectionPool` is the correct pairing. asyncpg is excluded because it is async-only. |
| SQLAlchemy | 2.0.x (pin `>=2.0.46,<2.1`) | ORM + query layer over psycopg3 | SQLAlchemy 2.0.46+ is the current stable series (2.1.0b1 is beta, do NOT use in production). Use the sync `Session` with `postgresql+psycopg` dialect. Gives you model definitions that Alembic autogenerates migrations from — critical for maintainability. Do not use raw psycopg3 SQL for ORM-level tables; use it only for the rare hand-tuned bulk insert. |
| Alembic | 1.18.x | Database schema migrations | The only standard migration tool for SQLAlchemy-backed projects. `alembic revision --autogenerate` inspects declared models and generates migration scripts. Day-one migrations are a hard requirement in PROJECT.md; Alembic delivers this. Version 1.18.4 is current. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `psycopg[binary,pool]` | 3.3.x | Sync connection pool for ingestor/engine | Use `ConnectionPool` as a module-level singleton; all services that are synchronous (ingestor, engine, worker) share this pattern. |
| `tenacity` | 9.1.x | Retry with exponential backoff + jitter | Used in the alerter service for Telegram delivery retries. `@retry(wait=wait_exponential_jitter(...), stop=stop_after_attempt(5))` is the standard pattern. Do NOT implement manual retry loops. |
| `pydantic-settings` | 2.13.x | `.env`-based configuration with type validation | `BaseSettings` reads env vars and `.env` files with type coercion and secret masking. Replaces `live_config.py` ad-hoc env parsing. One `Settings` class per service. |
| `python-telegram-bot` | 22.x | Telegram delivery in the alerter service | IMPORTANT: python-telegram-bot v20+ is fully async (asyncio required). The alerter service is isolated in its own Docker container — it can and should run its own asyncio event loop. This is the correct solution. Do NOT attempt synchronous Telegram delivery from ingestor/engine. The isolation boundary makes async safe here. |
| `httpx` | `>=0.27,<0.29` | HTTP client for health probes and outbound calls | Required by python-telegram-bot v22. Also usable for health endpoint checks in shadow-run comparator. Pin the range; python-telegram-bot pins this range as a hard constraint. |
| `pydantic` | 2.x | Alert payload validation and structured data models | Use for alert event schemas shared between services. Pydantic v2 is current; v1 is deprecated. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| `alembic` CLI | Generate and run migrations | `alembic upgrade head` in a Docker Compose init container or entrypoint script. Use `alembic revision --autogenerate -m "description"` to generate migration files during development. |
| `pg_isready` (bundled in postgres image) | Docker Compose healthcheck for PostgreSQL | Use `CMD pg_isready -U $POSTGRES_USER -d $POSTGRES_DB` as the healthcheck command. This is built into the official postgres Docker image — no extra tooling required. |
| `pytest` + `pytest-asyncio` | Test suite for all 24 behavioral invariants (test cases A–F) | Sync tests for ingestor/engine; async tests for alerter. `pytest-asyncio` handles the async test context cleanly. |
| python-dotenv | `.env` file loading fallback | `pydantic-settings` handles this natively, but `python-dotenv` is useful for local dev scripts outside the service entrypoint. |

---

## Installation

```bash
# Per-service requirements.txt (services share the same base pattern)

# DB access (ingestor, engine, worker)
pip install "psycopg[binary,pool]>=3.3,<3.4"
pip install "SQLAlchemy>=2.0.46,<2.1"
pip install "alembic>=1.18,<1.19"

# Config
pip install "pydantic-settings>=2.13,<3"
pip install "pydantic>=2.0,<3"

# Retry
pip install "tenacity>=9.1,<10"

# Alerter service only
pip install "python-telegram-bot>=22.0,<23"
pip install "httpx>=0.27,<0.29"

# Dev/test
pip install pytest pytest-asyncio
```

---

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| psycopg3 (sync) | asyncpg | Only if entire service stack adopts asyncio. asyncpg is faster for async workloads but is async-only — incompatible with the stdlib HTTP server in ingestor/engine. Never use asyncpg here. |
| SQLAlchemy 2.0 ORM | Raw psycopg3 SQL only | Acceptable for a tiny service with 1–2 tables and no migration needs. This project has a multi-table lifecycle schema with Alembic autogenerate requirement — ORM is justified. |
| Alembic | Yoyo migrations | Yoyo is SQL-file-first with no ORM coupling. Prefer it only when you explicitly do NOT want SQLAlchemy. Since this project uses SQLAlchemy, Alembic's autogenerate capability is a concrete productivity advantage. |
| Alembic | Raw SQL migration scripts | Viable for simple schemas. Becomes unmaintainable as alert lifecycle table evolves. Alembic provides rollback, dependency graph versioning, and autogeneration. |
| python-telegram-bot (async, in isolated service) | pyTelegramBotAPI (telebot, sync) | pyTelegramBotAPI 4.32 offers a synchronous `TeleBot` class and would work without asyncio. Choose it if you need synchronous Telegram calls inside a non-async process. For this project, the alerter is isolated — python-telegram-bot v22 is preferred for its richer retry handling and broader community support. |
| python-telegram-bot (async, in isolated service) | Raw httpx POST to Bot API | Valid, zero-dependency approach. `httpx.post(f"https://api.telegram.org/bot{TOKEN}/sendMessage", ...)` works fine synchronously. Use this if you want no Telegram library at all. Adds more boilerplate for rate limit handling and error parsing. |
| PostgreSQL outbox pattern (polling worker) | Redis + Celery / ARQ | Redis + Celery is overkill for a low-frequency alert service (< 100 alerts/day). ARQ requires asyncio. A polling worker querying the `alert_events` table for `status = 'created'` rows every 1–5 seconds is simpler, has zero extra infrastructure, and is completely debuggable. Add Redis/Celery only if throughput demands it — it will not. |
| tenacity | Manual retry loop with time.sleep | Never write manual retry loops. tenacity provides jitter, stop conditions, before/after callbacks, and logging hooks. The 20-line manual loop always has edge cases. |
| pydantic-settings | python-dotenv + os.getenv | `pydantic-settings` is strictly superior: type coercion, validation at startup, SecretStr masking, `.env` file support. os.getenv returns strings with no validation. |

---

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| psycopg2 | Legacy driver; psycopg3 is the official successor. psycopg2 lacks native async, has worse connection pool design, and is in maintenance-only mode. No reason to start a new project on it. | psycopg3 (`psycopg[binary,pool]`) |
| asyncpg | Async-only — fundamentally incompatible with the stdlib HTTP server used in ingestor/engine. Would require rewriting the existing proven server. | psycopg3 sync `ConnectionPool` |
| SQLAlchemy 2.1.x (beta) | 2.1.0b1 was released Jan 2026 — still beta. `pip install sqlalchemy` installs 2.0.48 stable. Pin to `<2.1` to avoid accidentally pulling the beta. | SQLAlchemy 2.0.x |
| Celery | Needs Redis or RabbitMQ (extra service), complex configuration, and is designed for high-throughput task processing. This system delivers < 10 alerts/session. Pure overhead. | PostgreSQL outbox pattern + threading.Thread polling worker |
| ARQ | Built on Redis and asyncio. Adds a Redis service and an asyncio requirement to every worker. Not justified for this alert volume. | Simple polling thread against `alert_events` table |
| `docker-compose` v1 (Python binary) | Deprecated and removed in Docker Desktop 4.x+. Use the `docker compose` v2 plugin (Go-based, ships with Docker Engine 24+). | `docker compose` v2 plugin |
| Hardcoded secrets / `os.environ.get("TOKEN", "default")` | PROJECT.md explicitly prohibits hardcoded credentials. Providing defaults for secrets in code means secrets leak into version control. | `pydantic-settings` with no default for secret fields — startup fails fast if not set. |
| FastAPI / Flask for ingestor | The existing `live_runner.py` uses stdlib HTTP (`http.server` / `BaseHTTPRequestHandler`). The system is proven and behavioral invariants must not change. Do not add a web framework to ingestor/engine — it creates migration risk with no benefit. | Preserve stdlib HTTP server in ingestor/engine |
| SQLAlchemy async session (`AsyncSession`) | The ingestor and engine run synchronous code paths. Using `AsyncSession` there requires adopting asyncio throughout the service, which breaks the existing code structure. The async session is only appropriate in the alerter service, and even there it is unnecessary complexity. | `Session` (sync) in ingestor/engine/worker; alerter can also use sync Session via its own thread pool |

---

## Stack Patterns by Variant

**For the ingestor service (stdlib HTTP, synchronous):**
- Use psycopg3 `ConnectionPool` as a module-level singleton
- Use SQLAlchemy 2.0 sync `Session` (context manager form: `with Session(engine) as session`)
- Do NOT introduce asyncio — the existing HTTP handler is synchronous and proven

**For the engine service (strategy evaluation, synchronous):**
- Same DB pattern as ingestor
- All writes to `alert_events` table use sync `Session`
- Strategy logic from existing modules must be imported unchanged

**For the alerter service (Telegram delivery, isolated container):**
- This service owns its asyncio event loop — no conflict with ingestor/engine
- Use `python-telegram-bot` v22 async API: `await bot.send_message(...)`
- Use `tenacity` with `wait_exponential_jitter` for rate limit handling
- Implements the outbox consumer: poll `alert_events WHERE status = 'created'`, attempt delivery, update to `delivered` / `failed`
- Idempotency key: `alert_id` column in `alert_events` — check before deliver to prevent duplicates on retry

**For the worker service (background processing, synchronous):**
- A single-threaded polling loop using `time.sleep(interval)` + psycopg3 sync `ConnectionPool`
- No Redis, no Celery — poll `alert_events` table directly
- Worker interval: 1–5 seconds is appropriate for this alert frequency

**For the postgres service:**
- Use official `postgres:16-alpine` Docker image
- Healthcheck: `CMD pg_isready -U $POSTGRES_USER -d $POSTGRES_DB`
- All dependent services use `depends_on: postgres: condition: service_healthy`

**For migrations:**
- Run Alembic as part of a dedicated `migrate` init container OR in the worker entrypoint before the loop starts
- `alembic upgrade head` on every deploy — idempotent and safe
- Never run `alembic downgrade` automatically; only manually when rolling back

**For the shadow-run mode:**
- Shadow mode is a runtime flag (`SHADOW_RUN=true` in `.env`), not a separate service
- Engine evaluates both legacy and new strategy paths; results are written to a comparison table
- Does not require any additional libraries beyond what is already listed

---

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| `psycopg 3.3.x` | `SQLAlchemy 2.0.x` via `postgresql+psycopg` dialect | Verified: SQLAlchemy 2.0's psycopg3 dialect is `postgresql+psycopg` (not `postgresql+psycopg3`). |
| `python-telegram-bot 22.x` | `httpx >=0.27,<0.29` | PTB pins this range as a hard requirement. Do not upgrade httpx outside this range without checking PTB release notes. |
| `alembic 1.18.x` | `SQLAlchemy 2.0.x` | Alembic 1.18 requires SQLAlchemy >= 1.3.0; fully compatible with 2.0.x. |
| `pydantic-settings 2.13.x` | `pydantic 2.x` | pydantic-settings 2.x requires pydantic 2.x. Do not mix with pydantic v1. |
| `Python 3.12` | All listed packages | All packages listed are tested against Python 3.9–3.13. Python 3.12 is the recommended target. |

---

## Docker Compose Service Architecture

This is the canonical startup dependency chain for this project:

```
postgres (healthcheck: pg_isready)
    └── worker (runs: alembic upgrade head, then polling loop)
    └── ingestor (depends_on: postgres service_healthy)
    └── engine (depends_on: postgres service_healthy)
    └── alerter (depends_on: postgres service_healthy)
```

Key Docker Compose patterns:
- Every Python service: `restart: unless-stopped`
- Health endpoints: implement `GET /health` returning 200 in each service using stdlib `http.server` (ingestor/engine/worker) or the same stdlib handler (alerter can also use a minimal stdlib thread)
- Health endpoint check in compose: `CMD curl -f http://localhost:PORT/health || exit 1` — verify curl is in the container image or use `wget` which is available in alpine
- Environment: all secrets via `.env` file mounted at compose root; `pydantic-settings` reads them at service startup; fail fast if required vars are absent

---

## Sources

- psycopg.org — Psycopg 3.3 release announcement (Dec 1, 2025), sync `ConnectionPool` docs — HIGH confidence
- pypi.org/project/psycopg — version 3.3.3 current confirmed — HIGH confidence
- sqlalchemy.org/blog — SQLAlchemy 2.0.44 (Oct 2025), 2.0.46+ current stable, 2.1.0b1 beta (Jan 2026) — HIGH confidence
- alembic.sqlalchemy.org — version 1.18.4 current — HIGH confidence
- pypi.org/project/tenacity — version 9.1.4 (Feb 2026) — HIGH confidence
- pypi.org/project/pydantic-settings — version 2.13.1 (Feb 2026) — HIGH confidence
- github.com/python-telegram-bot — v20+ fully async confirmed; v22.x current; no sync sendMessage — HIGH confidence
- docs.docker.com/compose — `depends_on: condition: service_healthy` pattern — HIGH confidence
- psycopg 3 async docs — confirms sync `ConnectionPool` is the non-asyncio path — HIGH confidence
- dasroot.net/posts/2026/02 — SQLAlchemy vs asyncpg performance comparison — MEDIUM confidence (third-party benchmark)
- fernandoarteaga.dev — psycopg3 vs asyncpg characteristics — MEDIUM confidence (blog, consistent with official docs)
- leapcell.io/blog — Celery vs ARQ comparison — MEDIUM confidence (blog, consistent with official Celery/ARQ docs)

---

*Stack research for: ORB-CRT Live Alert Bot 3.0 — Docker Compose + PostgreSQL + structured alert delivery*
*Researched: 2026-03-24*
