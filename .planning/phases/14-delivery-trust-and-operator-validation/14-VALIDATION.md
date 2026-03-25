---
phase: 14
slug: delivery-trust-and-operator-validation
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-25
---

# Phase 14 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 7.x |
| **Config file** | pyproject.toml |
| **Quick run command** | `pytest tests/unit/ -q` |
| **Full suite command** | `pytest tests/ -q` |
| **Estimated runtime** | ~30 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/unit/ -q`
- **After every plan wave:** Run `pytest tests/ -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 60 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 14-01-01 | 01 | 1 | LIVEOPS-03 | manual | `ls docs/runbooks/*.md` | ❌ W0 | ⬜ pending |
| 14-01-02 | 01 | 1 | LIVEOPS-03 | manual | `ls docs/runbooks/*.md \| wc -l` | ❌ W0 | ⬜ pending |
| 14-02-01 | 02 | 2 | DELIVERYOPS-01 | script | `python scripts/verify_delivery.py --help` | ❌ W0 | ⬜ pending |
| 14-02-02 | 02 | 2 | DELIVERYOPS-02 | manual | `grep -l TELEGRAM_FORCE_RETRY docs/runbooks/` | ❌ W0 | ⬜ pending |
| 14-02-03 | 02 | 2 | DELIVERYOPS-03 | script | `python scripts/verify_delivery.py --help \| grep evidence` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `docs/runbooks/` — directory created (no test stub; verified by file existence)
- [ ] `scripts/verify_delivery.py` — stub with CLI arg parser, --help works

*Phase 14 is primarily documentation/tooling — most verification is by file existence and script --help output, not pytest unit tests.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Runbook content completeness (7 sections each) | LIVEOPS-03 | Content review, not parseable by grep alone | Read each runbook, verify all 7 sections present |
| Forced-failure procedure safe to execute | DELIVERYOPS-02 | Requires live Docker stack + env var setup | Follow runbook 05, confirm DB shows retry_pending then delivered |
| Evidence record TRUSTED SUCCESS verdict | DELIVERYOPS-03 | Requires live stack execution | Run verify_delivery.py against a real alert, check verdict field |
| Telegram content match in evidence | DELIVERYOPS-01 | Requires live alert delivery in stack | Confirm provider_response->>'sent_text' matches alert fields |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 60s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
