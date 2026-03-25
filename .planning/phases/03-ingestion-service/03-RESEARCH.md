# Phase 3: Ingestion Service - Research

**Researched:** 2026-03-24
**Domain:** webhook intake, payload validation, normalization, persistence, duplicate rejection, internal engine handoff
**Confidence:** HIGH

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| INGEST-01 | Ingestor service accepts POST bar payloads from TradingView webhook bridge | FastAPI route layer on existing ingestor service skeleton |
| INGEST-02 | Ingestor validates payload shape and rejects malformed bars with structured 422 errors | Pydantic request models map directly to FastAPI 422 responses |
| INGEST-03 | Ingestor normalizes accepted bars and persists to `market_bars` | Phase 2 schema already provides the target table |
| INGEST-04 | Ingestor detects and rejects duplicate bars via stable content key | Can be implemented with a deterministic fingerprint before insert plus persisted duplicate rejection logging |
| INGEST-05 | Ingestor forwards normalized bars to engine service with raw bar id for audit linkage | Internal HTTP client call to engine stub is sufficient in this phase |

</phase_requirements>

---

## Summary

Phase 3 should be planned as two small execution slices. First, lock the external contract: add the bar payload model and a validation-only `POST` endpoint that proves malformed requests are rejected with structured `422` responses and no persistence side effects. Second, add the stateful behavior: normalize valid bars, persist to `market_bars`, reject duplicates with a stable content identity, and forward accepted bars to the engine with the persisted raw-bar id.

This sequencing keeps the ingestion boundary stable before database and network side effects are introduced. It also preserves the architecture boundary from TDS: ingestor accepts, validates, normalizes, persists, and hands off - but never decides strategy validity or alert semantics.

---

## Recommended Plan Split

### Plan 03-01

- add request DTOs / validation models
- add `POST` bar intake endpoint
- prove valid payload acceptance shape
- prove invalid payload `422` behavior
- no persistence yet
- no engine forwarding yet

### Plan 03-02

- add normalization helpers
- insert normalized bars into `market_bars`
- derive duplicate identity and reject duplicates cleanly
- forward accepted bars to engine over internal HTTP
- prove raw-bar id is included in forwarded payload

---

## Risks To Avoid

- mixing session or strategy logic into ingestor
- accepting payloads that do not map cleanly to the canonical bar contract
- persisting malformed bars before validation completes
- making duplicate detection depend on future strategy semantics
- coupling engine handoff to engine business logic instead of a stable transport contract

---

## Validation Targets

- valid payload returns success from ingestor endpoint
- missing required fields return structured `422`
- accepted bars persist to `market_bars`
- duplicate submissions do not create second rows
- forwarded payload includes `raw_bar_id`

---

## Sources

- `gsd_handoff/TDS.md`
- `.planning/ROADMAP.md`
- `.planning/REQUIREMENTS.md`
- existing Phase 2 schema in `services/shared/db/models.py`
- existing ingestor skeleton in `services/ingestor/app/main.py`

---

*Phase: 03-ingestion-service*
*Research date: 2026-03-24*
