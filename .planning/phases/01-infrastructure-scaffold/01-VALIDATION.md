---
phase: 1
slug: infrastructure-scaffold
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-24
---

# Phase 1 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | pytest.ini or pyproject.toml (Wave 0 creates) |
| **Quick run command** | `pytest tests/ -x -q` |
| **Full suite command** | `pytest tests/ -v` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/ -x -q`
- **After every plan wave:** Run `pytest tests/ -v`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 30 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 1-01-01 | 01 | 1 | INFRA-01 | integration | `docker compose up --wait && docker compose ps` | ✅ | ⬜ pending |
| 1-01-02 | 01 | 1 | INFRA-01 | integration | `docker compose run --rm ingestor date` | ✅ | ⬜ pending |
| 1-02-01 | 02 | 1 | INFRA-03 | unit | `pytest tests/test_settings.py -x -q` | ❌ W0 | ⬜ pending |
| 1-02-02 | 02 | 1 | INFRA-04 | integration | `curl -f http://localhost:8001/health && curl -f http://localhost:8001/ready` | ✅ | ⬜ pending |
| 1-03-01 | 03 | 2 | INFRA-05 | integration | `docker compose run --rm alembic alembic upgrade head` | ✅ | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/test_settings.py` — stubs for INFRA-03 (env validation)
- [ ] `tests/conftest.py` — shared fixtures (db URL, settings)
- [ ] `pytest` install — if no framework detected

*If none: "Existing infrastructure covers all phase requirements."*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| `docker compose up` shows no race condition on first boot | INFRA-01 | Timing-dependent, requires fresh volume state | Run `docker compose down -v && docker compose up`, observe startup order in logs |
| Timezone shows America/Chicago inside container | INFRA-01 | Requires live container inspection | `docker compose exec ingestor date` — must show CDT or CST offset |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
