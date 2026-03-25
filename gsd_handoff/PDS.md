Product Design Specification (PDS)
## Project: Governed Live Alert Bot Rebuild
## Target Platform: GSD-based rebuild using Docker + PostgreSQL

## 1. Product Summary

This product is a governed, alert-only trading decision system that evaluates live market data for two approved strategy lanes:

- `V3_ORW30 / ORB` — primary certified benchmark/control strategy
- `CRT-P8b` — secondary provisional strategy, evaluated only when ORB is not usable under ORB’s own governed rules

The system processes closed market bars, applies session and routing logic, evaluates strategy eligibility, and surfaces qualified alerts to the operator through Telegram.

The product does **not** place trades, auto-execute orders, or blend strategies.

---

## 2. Product Goal

Rebuild the current live alert bot into a cleaner, leaner, more maintainable system using:

- Docker / Docker Compose
- PostgreSQL
- explicit auditability
- clear service boundaries
- preserved proven live behavior

The rebuild must preserve already-validated strategy behavior while improving deployment cleanliness, persistence, observability, and future maintainability.

---

## 3. Primary Users

### 3.1 Operator
The human operator monitors alerts and decides whether to act on them.

### 3.2 Developer / Maintainer
A technical operator or future agent framework that needs a stable, auditable, containerized system that is easy to inspect, extend, and test.

---

## 4. Core Product Scope

The product must:

1. ingest live bar-close market data
2. maintain correct Chicago session governance
3. evaluate ORB first
4. evaluate CRT only after governed ORB disqualification
5. generate structured alert events for qualified setups
6. deliver surfaced alerts via Telegram
7. persist all critical decisions and delivery states
8. support shadow-run validation before cutover

---

## 5. Governing Strategy Roles

### 5.1 ORB
- status: certified canonical benchmark / control strategy
- role: primary strategy
- routing position: always first

### 5.2 CRT-P8b
- status: active provisional CRT baseline
- role: secondary strategy
- routing position: only after ORB is not usable under ORB’s own governed rules

### 5.3 FVG-P3
- status: reserve research baseline only
- role: excluded from active live flow

---

## 6. Core Functional Requirements

### 6.1 Market Data Intake
The system must accept normalized bar payloads containing:
- timestamp
- open
- high
- low
- close
- vwap
- major_news

The system must process **closed bars only**.

### 6.2 Session Governance
The system must operate in `America/Chicago` and preserve:
- OR window behavior
- eligible trade window behavior
- day reset behavior
- closed-bar timing discipline

### 6.3 Routing Hierarchy
The system must enforce:
- ORB first
- CRT only after ORB is not usable under governed rules
- no off-hours CRT activation
- no ORB/CRT blending

### 6.4 Alert Generation
When a setup becomes actionable, the system must generate a structured alert including:
- strategy name
- timestamp
- instrument
- direction
- entry
- stop
- target
- alert ID
- provisional label if CRT

### 6.5 Telegram Delivery
Telegram is the delivery layer only.

The system must:
- send surfaced alerts to Telegram
- handle retries
- prevent duplicate alert spam
- persist delivery attempts and results

### 6.6 Auditability
The system must persist enough information to reconstruct:
- input bar
- session state
- ORB review
- CRT review
- routing outcome
- surfaced alert / suppressed alert
- Telegram delivery state

---

## 7. Critical Behavioral Requirements

The rebuild must preserve these behaviors exactly unless later governed changes are explicitly approved.

### 7.1 Off-hours behavior
Outside the eligible trade window:
- ORB may be reviewed as inactive/off-hours
- CRT must remain not eligible
- no alerts may surface

### 7.2 OR-building behavior
During the OR build period:
- ORB must remain in OR-building state
- CRT must remain blocked
- no alerts may surface

### 7.3 ORB disqualification behavior
When ORB reaches a valid same-day disqualification state such as `or_width_invalid`:
- ORB does not surface an alert
- CRT may become eligible
- no strategy blending occurs

### 7.4 CRT first-alert timing behavior
The first CRT alert must fire when the setup becomes actionable at:
- `crt_entry_admitted_waiting_progress`

The first CRT alert must **not** be generated from later retrospective or follow-up states such as:
- target reached
- progress checkpoint states
- post-entry outcome states

### 7.5 No duplicate first alerts
A later state transition must not create a second “initial” alert for the same setup.

---

## 8. Product Non-Goals

The product must not:

- auto-execute trades
- place orders
- blend ORB and CRT logic
- promote CRT as certified-equivalent to ORB
- include FVG in active live routing
- use Telegram as a decision engine
- rely on incomplete bars
- silently reinterpret governed strategy behavior

---

## 9. Quality Attributes

The rebuilt product should optimize for:

- correctness
- auditability
- determinism
- maintainability
- deployment simplicity
- observability
- idempotent alerting
- safe shadow-run comparison

---

## 10. Success Criteria

The rebuild is successful only if it can prove:

1. off-hours false alerts do not occur
2. ORB-first / CRT-secondary routing is preserved
3. CRT does not activate off-hours
4. CRT first alert timing is preserved at entry admission
5. later CRT progression does not generate the initial alert
6. Telegram sends surfaced alerts without duplication
7. decisions remain reconstructable from persistence
8. shadow-run results are acceptable against the current bot

---

## 11. Cutover Rule

The rebuilt system must not replace the legacy system until it has passed defined acceptance tests and demonstrated acceptable parity in shadow mode.