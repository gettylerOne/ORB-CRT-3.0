# Requirements: ORB-CRT Live Alert Bot 3.0 v1.1

**Defined:** 2026-03-25
**Milestone:** v1.1 Live Alert Operationalization
**Core Value:** Governed strategy evaluation with zero behavioral drift: the right alert fires at the right moment with a complete reconstructable audit trail, and the wrong alerts are provably suppressed.

## v1.1 Requirements

### Operational Guardrails

- [ ] **LIVEOPS-01**: Live operation remains Telegram delivery-only; no auto-execution, broker actions, or non-Telegram decision side effects are introduced
- [ ] **LIVEOPS-02**: Production-facing runtime configuration preserves v1.0 governance unchanged: ORB-first, CRT-secondary, CRT only after governed ORB disqualification, no blending, first CRT alert at `crt_entry_admitted_waiting_progress`
- [x] **LIVEOPS-03**: Operator-facing runbooks/checklists define safe startup, restart, rollback, and replay procedures for the live stack without requiring ad hoc tribal knowledge

### Delivery Trust

- [x] **DELIVERYOPS-01**: Telegram alert delivery correctness is operator-verifiable from persisted evidence, including dedupe outcomes, retry states, and final delivery status
- [x] **DELIVERYOPS-02**: A forced failed-delivery path can be exercised safely in an operational environment to prove retry recovery without causing duplicate live sends
- [x] **DELIVERYOPS-03**: Live alert validation distinguishes trusted operational success from partial or ambiguous success by requiring explicit evidence capture, not narrative confirmation

### Cutover Validation

- [ ] **CUTOVER-01**: A fresh representative shadow replay remains executable against the current operational stack with persisted comparison evidence
- [ ] **CUTOVER-02**: Shadow parity remains a hard gate for trust expansion; zero critical divergences are required before declaring cutover-safe behavior
- [ ] **CUTOVER-03**: Each operational validation cycle ends with an explicit evidence-backed outcome record (`pass`, `hold`, or `rollback`) tied to replay, delivery, and governance checks

---

## Future Requirements

- [ ] Operator dashboards or richer observability surfaces beyond persisted DB evidence
- [ ] Automated recurring parity runs or scheduled drift detection
- [ ] Broader alert-channel support beyond Telegram delivery-only

---

## Out of Scope

| Feature | Reason |
|---------|--------|
| Trade execution / broker connectivity | Governance remains alert-only |
| ORB/CRT blending or hybrid routing changes | v1.1 preserves proven governance, it does not redesign it |
| Reopening certified strategy logic | Operationalization milestone, not strategy reimplementation |
| Declaring parity from stale historical artifacts alone | v1.1 requires fresh evidence-backed validation |

---

## Traceability

| Requirement | Phase | Status |
|-------------|-------|--------|
| LIVEOPS-01 | Phase 13 | Planned |
| LIVEOPS-02 | Phase 13 | Planned |
| LIVEOPS-03 | Phase 14 | Complete |
| DELIVERYOPS-01 | Phase 14 | Complete |
| DELIVERYOPS-02 | Phase 14 | Complete |
| DELIVERYOPS-03 | Phase 14 | Complete |
| CUTOVER-01 | Phase 15 | Planned |
| CUTOVER-02 | Phase 15 | Planned |
| CUTOVER-03 | Phase 15 | Planned |

**Coverage:**
- v1.1 requirements: 9 total
- Mapped to phases: 9
- Unmapped: 0

---
*Requirements defined: 2026-03-25 for v1.1 Live Alert Operationalization*
