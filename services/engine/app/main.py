from fastapi import FastAPI
from fastapi import Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.alerter_client import forward_surfaced_alerts
from app.config import settings
from app.crt_engine import blocked_crt_decision
from app.crt_engine import decision_view as crt_decision_view
from app.crt_engine import get_crt_engine
from app.delivery_schemas import DeliveryRequest
from app.orb_engine import decision_view
from app.orb_engine import get_orb_engine
from app.repository import persist_alert_events
from app.repository import persist_routing_outcome
from app.schemas import EngineBarPayload
from app.repository import persist_strategy_decision
from app.repository import persist_session_snapshot
from app.router import StrategyRouter
from app.session_clock import classify_session

app = FastAPI(title=settings.service_name)
last_ingested_bar: dict | None = None
router = StrategyRouter()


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
    except Exception:
        return Response(
            content='{"status": "error", "detail": "db unreachable"}',
            status_code=503,
            media_type="application/json",
        )


@app.post("/ingest")
async def ingest_bar(payload: EngineBarPayload):
    global last_ingested_bar
    classification = classify_session(payload.ts)
    persisted_snapshot = await persist_session_snapshot(
        settings.database_url,
        payload.raw_bar_id,
        classification,
    )
    orb_engine = get_orb_engine(payload.instrument)
    orb_decision = orb_engine.on_bar(payload, classification)
    persisted_orb_decision = await persist_strategy_decision(
        settings.database_url,
        payload.raw_bar_id,
        persisted_snapshot.session_snapshot_id,
        orb_decision,
    )
    if classification.eligible_trade_window:
        crt_engine = get_crt_engine(payload.instrument)
        crt_decision = crt_engine.on_bar(payload)
    else:
        crt_decision = blocked_crt_decision(
            payload,
            classification.suppression_reason or classification.session_phase,
        )
    persisted_crt_decision = await persist_strategy_decision(
        settings.database_url,
        payload.raw_bar_id,
        persisted_snapshot.session_snapshot_id,
        crt_decision,
    )
    routing_decision = router.route(payload, classification, orb_decision, crt_decision)
    persisted_routing = await persist_routing_outcome(
        settings.database_url,
        payload.raw_bar_id,
        persisted_snapshot.session_snapshot_id,
        routing_decision,
    )
    persisted_alerts = await persist_alert_events(
        settings.database_url,
        routing_decision.surfaced_alerts,
        payload.raw_bar_id,
        classification.session_day,
        payload.instrument,
    )
    forwarded_alerts = await forward_surfaced_alerts(
        settings.alerter_base_url,
        [
            DeliveryRequest(
                alert_event_id=persisted_row.alert_event_id,
                raw_bar_id=payload.raw_bar_id,
                session_day=classification.session_day,
                instrument=payload.instrument,
                strategy=alert.strategy,
                strategy_name=alert.strategy_name,
                alert_id=alert.alert_id,
                alert_text=alert.alert_text,
                provisional=alert.provisional,
                direction=alert.direction,
                entry=alert.entry,
                stop=alert.stop,
                target=alert.target,
                qualification_basis=alert.qualification_basis,
                setup_id=alert.setup_id,
                surfaced_at=alert.surfaced_at,
                source_phase=alert.source_phase,
                decision_payload=alert.decision_payload,
            )
            for alert, persisted_row in zip(routing_decision.surfaced_alerts, persisted_alerts, strict=True)
        ],
    )
    orb_state = decision_view(orb_decision)
    crt_state = crt_decision_view(crt_decision)
    last_ingested_bar = {
        **payload.model_dump(mode="json"),
        "session_snapshot_id": persisted_snapshot.session_snapshot_id,
        "orb_strategy_decision_id": persisted_orb_decision.strategy_decision_id,
        "crt_strategy_decision_id": persisted_crt_decision.strategy_decision_id,
        "routing_outcome_id": persisted_routing.routing_outcome_id,
        "alert_event_ids": [row.alert_event_id for row in persisted_alerts],
        "session_day": classification.session_day.isoformat(),
        "local_ts": classification.local_ts.isoformat(),
        "in_or_window": classification.in_or_window,
        "eligible_trade_window": classification.eligible_trade_window,
        "bar_closed": classification.bar_closed,
        "session_phase": classification.session_phase,
        "suppressed": classification.suppression_reason is not None,
        "suppression_reason": classification.suppression_reason,
        **orb_state,
        **crt_state,
        "orb_eligible": routing_decision.orb_eligible,
        "crt_eligible": routing_decision.crt_eligible,
        "route_phase": routing_decision.route_phase,
        "surfaced_count": len(routing_decision.surfaced_alerts),
        "surfaced_strategies": [alert.strategy for alert in routing_decision.surfaced_alerts],
        "delivery_statuses": [row.delivery_status for row in forwarded_alerts],
    }
    return {
        "status": "accepted",
        "raw_bar_id": payload.raw_bar_id,
        "session_snapshot_id": persisted_snapshot.session_snapshot_id,
        "orb_strategy_decision_id": persisted_orb_decision.strategy_decision_id,
        "crt_strategy_decision_id": persisted_crt_decision.strategy_decision_id,
        "routing_outcome_id": persisted_routing.routing_outcome_id,
        "alert_event_ids": [row.alert_event_id for row in persisted_alerts],
        "orb_phase": orb_decision.phase,
        "orb_fired": orb_decision.fired,
        "crt_phase": crt_decision.phase,
        "crt_fired": crt_decision.fired,
        "route_phase": routing_decision.route_phase,
        "suppressed": classification.suppression_reason is not None,
    }


@app.get("/ingest/last")
async def get_last_ingested_bar():
    return {"last_bar": last_ingested_bar}
