---
phase: 8
slug: shadow-run-acceptance-gate
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-24
---

# Phase 8 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest (already in pyproject.toml) |
| **Config file** | `pyproject.toml` — `[tool.pytest.ini_options]` |
| **Quick run command** | `pytest tests/unit/ -m "not smoke" -x` |
| **Full suite command** | `pytest tests/unit/ tests/smoke/ -x` (requires Docker stack) |
| **Estimated runtime** | ~30 seconds (unit), ~120 seconds (full with smoke) |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/unit/ -m "not smoke" -x`
- **After every plan wave:** Run `pytest tests/unit/ -m "not smoke" -x`
- **Before `/gsd:verify-work`:** Full suite must be green (unit + smoke)
- **Max feedback latency:** 30 seconds (unit), 120 seconds (full)

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 08-??-01 | TBD | 0 | SHADOW-01 | unit | `pytest tests/unit/test_shadow_config.py -x` | ❌ W0 | ⬜ pending |
| 08-??-02 | TBD | 0 | SHADOW-01 | smoke | `pytest tests/smoke/test_shadow_stack.py -m smoke -x` | ❌ W0 | ⬜ pending |
| 08-??-03 | TBD | 0 | SHADOW-02 | unit | `pytest tests/unit/test_shadow_comparator.py -x` | ❌ W0 | ⬜ pending |
| 08-??-04 | TBD | 0 | SHADOW-03 | unit | `pytest tests/unit/test_acceptance_a_session.py -x` | ❌ W0 | ⬜ pending |
| 08-??-05 | TBD | 0 | SHADOW-03 | unit | `pytest tests/unit/test_acceptance_b_orb.py -x` | ❌ W0 | ⬜ pending |
| 08-??-06 | TBD | 0 | SHADOW-03 | unit | `pytest tests/unit/test_acceptance_c_crt.py -x` | ❌ W0 | ⬜ pending |
| 08-??-07 | TBD | 0 | SHADOW-03 | unit | `pytest tests/unit/test_acceptance_d_payload.py -x` | ❌ W0 | ⬜ pending |
| 08-??-08 | TBD | 0 | SHADOW-03 | unit | `pytest tests/unit/test_acceptance_e_persistence.py -x` | ❌ W0 | ⬜ pending |
| 08-??-09 | TBD | 0 | SHADOW-03 | unit | `pytest tests/unit/test_acceptance_f_parity.py -x` | ❌ W0 | ⬜ pending |
| 08-??-10 | TBD | 0 | SHADOW-04 | unit | `pytest tests/unit/test_parity_verdict.py -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/unit/test_shadow_comparator.py` — stubs for SHADOW-02 comparator logic
- [ ] `tests/unit/test_acceptance_a_session.py` — stubs for A1, A2, A3 (session/off-hours)
- [ ] `tests/unit/test_acceptance_b_orb.py` — stubs for B1, B2, B3 (ORB routing)
- [ ] `tests/unit/test_acceptance_c_crt.py` — stubs for C1, C2, C3, C4, C5 (CRT progression)
- [ ] `tests/unit/test_acceptance_d_payload.py` — stubs for D1, D2, D3 (alert payload contracts)
- [ ] `tests/unit/test_acceptance_e_persistence.py` — stubs for E1, E2, E3 (persistence/audit)
- [ ] `tests/unit/test_acceptance_f_parity.py` — stubs for F1, F2, F3, F4, F5 (shadow parity)
- [ ] `tests/unit/test_parity_verdict.py` — stubs for SHADOW-04 verdict logic
- [ ] `tests/smoke/test_shadow_stack.py` — smoke test for SHADOW-01 Docker Compose shadow stack
- [ ] `tests/unit/test_shadow_config.py` — config check for `TELEGRAM_MODE=stub`

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Shadow stack starts without errors | SHADOW-01 | Requires live Docker environment | Run `docker-compose -f docker-compose.yml -f docker-compose.shadow.yml up` and verify no exit codes |
| Parity PASS on representative session replay | SHADOW-04 | Requires populated `market_bars` table | Run `python scripts/parity_verdict.py --min-bars 10` and verify output contains `PARITY VERDICT: PASS` |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 30s (unit) / 120s (full)
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
