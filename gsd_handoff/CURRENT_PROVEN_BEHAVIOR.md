# CURRENT_PROVEN_BEHAVIOR

## Purpose
This document records the live behavior already proven in the current Telegram/ORB bot project before the GSD rebuild. It exists to prevent behavioral drift during the rewrite.

## Current governed strategy stack
- `V3_ORW30 / ORB`
  - status: certified canonical benchmark / control strategy
  - role: primary strategy
- `CRT-P8b`
  - status: active provisional CRT baseline
  - role: secondary strategy
- `FVG-P3`
  - status: reserve research baseline only
  - role: excluded from active live alert flow

## Current live runtime path
- TradingView
- ngrok
- `bridge_tradingview.py`
- `live_runner.py`

## Current proven runtime behavior

### 1. Market data ingestion works
The current live system successfully receives bar-close payloads from TradingView through the bridge and into the live runtime.

Proven path:
- TradingView sends webhook payload
- bridge normalizes and forwards
- runtime receives `/bar`
- audit log records `bar_received`

### 2. Session gating works
The runtime correctly uses session timing in `America/Chicago`.

Observed/proven behaviors:
- before the tradeable session context, ORB is reviewed as `outside_trade_window`
- during 08:30–08:45 CT, ORB enters `building_or`
- after the OR window closes, ORB can transition into a usable or disqualified day-level state
- after the governed trade window ends, both ORB and CRT are blocked from surfacing alerts

### 3. ORB-primary routing works
ORB is always evaluated first.

Observed/proven behaviors:
- off-hours: ORB reviewed, CRT blocked
- OR window building: ORB reviewed, CRT blocked
- only after a same-day ORB disqualification state can CRT become eligible

### 4. Off-hours CRT blocking works
A previous router bug allowed CRT review to open simply because ORB was inactive off-hours. That bug was corrected.

Current proven behavior:
- ORB phase `outside_trade_window` does not make CRT eligible
- router logs show:
  - `orb_eligible: false`
  - `crt_eligible: false`
  - route phase equivalent to off-hours / outside eligible trade window
- CRT is logged as `crt_not_eligible`
- no off-hours CRT alert is surfaced

### 5. ORB invalidation can hand off to CRT correctly
A proven same-day ORB disqualification case is:
- `or_width_invalid`

Observed/proven behavior:
- after ORB reaches `or_width_invalid` inside the governed session/day context, CRT becomes eligible to evaluate
- this handoff occurs without ORB/CRT blending

### 6. CRT lane works as a separate governed lane
CRT is evaluated only after ORB is not usable under ORB’s own governed rules.

Observed/proven CRT states include:
- `no_pending_setup`
- `waiting_after_setup`
- `crt_trigger_not_ready`
- `crt_close_location_failed`
- `crt_entry_admitted_waiting_progress`

These represent normal CRT review progression and do not imply alerting unless the proper actionable state is reached.

### 7. CRT live alert timing was corrected
A previous live-alert timing bug caused the first CRT dry-run alert to fire too late from retrospective states such as `target_reached`.

That bug was corrected.

Current proven behavior:
- the first CRT dry-run alert now fires at:
  - `crt_entry_admitted_waiting_progress`
- later states such as target/progress are retained for audit only
- the initial alert is no longer generated from retrospective completion states

### 8. Dry-run alerting works
The live runtime can surface dry-run alerts with structured payloads and audit logging.

A proven CRT dry-run alert now includes:
- strategy identity
- direction
- entry
- stop
- target
- alert ID
- provisional labeling for CRT
- qualification basis aligned with entry admission

### 9. Telegram delivery is not yet enabled
The current system has proven strategy evaluation and dry-run alert generation.
Telegram delivery has not yet been enabled in the current project state.

### 10. No trade execution exists
The current system is alert-only.
There is no automated trade execution path and none is allowed in the governed active flow.

## Current proven architectural separation
The current bot already respects these boundaries:
- bridge = transport/normalization layer only
- runtime = live strategy evaluation
- router = ORB-first / CRT-secondary decision gating
- logging = audit trail
- Telegram = not yet active
- no decision logic should live in Telegram delivery

## What this document is for
This document is the behavioral baseline for the GSD rebuild.
Any new architecture, storage layer, or service decomposition must preserve these proven behaviors unless an explicit governed change is approved.