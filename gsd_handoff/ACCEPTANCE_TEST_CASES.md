ACCEPTANCE_TEST_CASES.md

## Purpose
These acceptance tests define what the GSD rebuild must prove before it is trusted as a replacement for the current live alert bot.

## Test format
Each test should verify:
- input/session condition
- expected ORB behavior
- expected CRT behavior
- expected routing outcome
- expected alerting outcome
- expected audit trail

---

## A. Session and off-hours tests

### A1. Off-hours bar blocks both strategies
**Given**
- a closed bar arrives outside the governed eligible trade window

**Expect**
- ORB reviewed with off-hours / outside trade window state
- CRT not eligible
- router indicates outside eligible trade window
- no surfaced alerts
- audit trail records:
  - `bar_received`
  - `orb_reviewed`
  - `routing_outcome`
  - `crt_not_eligible`

### A2. OR window build state blocks CRT
**Given**
- a closed bar arrives during 08:30–08:45 CT

**Expect**
- ORB enters/builds OR state
- CRT not eligible
- no surfaced alerts
- audit trail records ORB as building OR and CRT blocked

### A3. Post-session bars do not surface alerts
**Given**
- a closed bar arrives after the governed trade window ends

**Expect**
- no ORB or CRT alert surfaced
- CRT blocked
- audit remains present

---

## B. ORB routing tests

### B1. ORB remains first decision lane
**Given**
- a valid governed session context

**Expect**
- ORB always evaluated first
- CRT not evaluated as a substitute unless ORB reaches a real same-day disqualification state

### B2. ORB disqualification enables CRT
**Given**
- ORB reaches `or_width_invalid` during the governed same-day session

**Expect**
- ORB does not surface an alert
- CRT becomes eligible
- router reflects ORB not usable and CRT eligible
- no ORB/CRT blending

### B3. Generic ORB inactivity does not enable CRT
**Given**
- ORB is `outside_trade_window` or otherwise generically inactive

**Expect**
- CRT does not become eligible
- no false secondary-lane activation

---

## C. CRT progression tests

### C1. CRT no-setup path produces no alert
**Given**
- CRT is eligible after ORB disqualification
- CRT state remains `no_pending_setup`

**Expect**
- no CRT alert surfaced
- audit shows CRT reviewed with no setup

### C2. CRT intermediate states produce no premature alert
**Given**
- CRT is progressing through non-actionable states such as:
  - `waiting_after_setup`
  - `crt_trigger_not_ready`
  - `crt_close_location_failed`

**Expect**
- no surfaced alert
- audit trail logs progression only

### C3. CRT first actionable alert fires at entry admission
**Given**
- CRT reaches `crt_entry_admitted_waiting_progress`

**Expect**
- first and only initial CRT alert is surfaced immediately at that state
- surfaced alert includes:
  - strategy = `CRT-P8b`
  - provisional labeling
  - instrument
  - direction
  - entry
  - stop
  - target
  - alert ID
- audit logs show:
  - CRT reviewed at entry-admitted state
  - surfaced alert event for that same setup

### C4. CRT later progress states do not generate the first alert
**Given**
- CRT has already surfaced its initial alert
- later states occur such as:
  - progress checkpoint reached
  - target reached
  - progress failure

**Expect**
- no second initial alert
- later states logged as audit/progression only

### C5. No duplicate CRT alert spam
**Given**
- the same CRT setup remains active across subsequent bar processing

**Expect**
- no duplicate “first alert” for the same setup
- dedupe behavior recorded in persistence/logs if applicable

---

## D. Alert payload tests

### D1. ORB alert payload contract
**If** ORB surfaces an alert, it must include:
- strategy name
- instrument
- timestamp
- direction
- entry
- stop
- target
- alert ID

### D2. CRT alert payload contract
**If** CRT surfaces an alert, it must include:
- strategy name
- provisional label
- instrument
- timestamp
- direction
- entry
- stop
- target
- alert ID

### D3. Telegram is delivery only
**Given**
- a strategy does not mark a setup as surfaced/fired

**Expect**
- Telegram does not independently create an alert

---

## E. Persistence and audit tests

### E1. Every processed bar creates a reconstructable audit trail
**Expect**
- persisted records can reconstruct:
  - bar input
  - session state
  - ORB review
  - CRT review
  - routing outcome
  - surfaced alert or suppression reason

### E2. Suppressed paths are persisted
**Given**
- no alert is surfaced

**Expect**
- persistence still shows why

### E3. Delivery lifecycle is persisted
**If** Telegram delivery is enabled later, persistence must record:
- created
- surfaced
- delivery attempt count
- delivered / failed / suppressed / deduped

---

## F. Shadow-run parity tests

### F1. Off-hours parity
Run old and new systems on the same off-hours bars.

**Expect**
- both block CRT
- both surface no alerts

### F2. OR-window parity
Run old and new systems on the same 08:30–08:45 bars.

**Expect**
- both keep ORB in building state
- both keep CRT blocked

### F3. ORB invalidation parity
Run old and new systems on a day with ORB invalidation.

**Expect**
- both disqualify ORB the same way
- both open CRT eligibility the same way

### F4. CRT actionable-entry parity
Run old and new systems on a day where CRT reaches entry admission.

**Expect**
- both reach the same actionable CRT state
- both fire the first CRT alert at entry admission
- neither waits for retrospective target/progress states to generate the initial alert

### F5. No-regression cutover rule
The new system may replace the old system only after:
- no off-hours false alerts
- no duplicate first alerts
- ORB-first / CRT-secondary behavior matches
- CRT entry-timing behavior matches
- auditability remains intact