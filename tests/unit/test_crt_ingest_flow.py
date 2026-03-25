import importlib
import os
import sys
from unittest.mock import AsyncMock
from unittest.mock import patch

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SERVICES_ROOT = os.path.join(WORKSPACE_ROOT, "services")
ENGINE_PATH = os.path.join(SERVICES_ROOT, "engine")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


@pytest.fixture()
def engine_app(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ENGINE_PATH)

    original_path = sys.path.copy()
    engine_path = os.path.abspath(ENGINE_PATH)
    workspace_root = os.path.abspath(WORKSPACE_ROOT)
    sys.path = [engine_path, workspace_root] + [p for p in original_path if os.path.abspath(p) not in {engine_path, workspace_root}]

    _reset_app_modules()
    try:
        module = importlib.import_module("app.main")
        yield module
    finally:
        _reset_app_modules()
        sys.path = original_path


def test_ingest_orders_session_orb_crt_routing_and_alert_persistence(engine_app):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from starlette.testclient import TestClient

    payload = {
        "raw_bar_id": 777,
        "instrument": "MES",
        "ts": "2026-03-24T13:45:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }
    events = []
    session_result = importlib.import_module("app.schemas").PersistedSessionSnapshot(session_snapshot_id=55)
    strategy_result = importlib.import_module("app.orb_schemas").PersistedStrategyDecision(strategy_decision_id=91)
    strategy_result_crt = importlib.import_module("app.crt_schemas").PersistedStrategyDecision(strategy_decision_id=92)
    routing_result = importlib.import_module("app.router_schemas").PersistedRoutingOutcome(routing_outcome_id=93)
    alert_event = importlib.import_module("app.router_schemas").PersistedAlertEvent(alert_event_id=94)
    orb_decision = importlib.import_module("app.orb_schemas").OrbDecision(
        strategy_name="ORB",
        phase="watch_long_retest",
        fired=False,
        decision_payload={"raw_result": {"phase": "watch_long_retest", "decision": {"action": "LONG", "grade": "A"}}},
        created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
    )
    crt_decision = importlib.import_module("app.crt_schemas").CrtDecision(
        strategy_name="CRT-P8b",
        phase="crt_entry_admitted_waiting_progress",
        fired=True,
        decision_payload={
            "decision": {"direction": "SHORT", "reasons": ["entry_admitted"], "provisional": True},
            "raw_result": {"entry_price": 100, "stop_price": 101, "target_price": 98, "qualified_by": "entry_admitted"},
        },
        created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
        alert_id="crt-1",
        alert_text="crt fired",
    )
    routing_decision = importlib.import_module("app.router_schemas").RouterDecision(
        orb_eligible=True,
        crt_eligible=True,
        orb_phase="watch_long_retest",
        crt_phase="crt_entry_admitted_waiting_progress",
        route_phase="crt_alert_fired",
        surfaced_alerts=[
            importlib.import_module("app.router_schemas").SurfacedAlert(
                strategy="CRT-P8b",
                strategy_name="CRT-P8b",
                alert_id="crt-1",
                alert_text="crt fired",
                provisional=True,
                precedence=2,
                direction="SHORT",
                entry="100",
                stop="101",
                target="98",
                qualification_basis="entry_admitted",
                setup_id="crt-1",
                surfaced_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
                source_phase="crt_entry_admitted_waiting_progress",
                decision_payload={},
            )
        ],
        created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
    )

    class _FakeOrbEngine:
        def on_bar(self, incoming_payload, classification):
            events.append(("orb", incoming_payload.raw_bar_id, classification.session_phase))
            return orb_decision

    class _FakeCrtEngine:
        def on_bar(self, incoming_payload):
            events.append(("crt", incoming_payload.raw_bar_id))
            return crt_decision

    class _FakeRouter:
        def route(self, incoming_payload, classification, orb_in, crt_in):
            events.append(("router", incoming_payload.raw_bar_id, orb_in.phase, crt_in.phase))
            return routing_decision

    async def _persist_session(*args):
        events.append(("session", args[1]))
        return session_result

    async def _persist_strategy(*args):
        decision = args[3]
        events.append(("strategy", args[1], args[2], decision.phase))
        return strategy_result if decision.strategy_name == "ORB" else strategy_result_crt

    async def _persist_routing(*args):
        events.append(("routing", args[1], args[2], args[3].route_phase))
        return routing_result

    async def _persist_alerts(*args):
        events.append(("alerts", args[2], args[3], args[4], len(args[1])))
        return [alert_event]

    with patch.object(engine_app, "persist_session_snapshot", AsyncMock(side_effect=_persist_session)), patch.object(
        engine_app, "persist_strategy_decision", AsyncMock(side_effect=_persist_strategy)
    ), patch.object(engine_app, "persist_routing_outcome", AsyncMock(side_effect=_persist_routing)), patch.object(
        engine_app, "persist_alert_events", AsyncMock(side_effect=_persist_alerts)
    ), patch.object(
        engine_app,
        "forward_surfaced_alerts",
        AsyncMock(
            return_value=[
                importlib.import_module("app.delivery_schemas").DeliveryForwardResult(
                    alert_event_id=94,
                    delivery_status="delivered",
                    attempt_number=1,
                )
            ]
        ),
    ), patch.object(engine_app, "get_orb_engine", return_value=_FakeOrbEngine()), patch.object(
        engine_app, "get_crt_engine", return_value=_FakeCrtEngine()
    ), patch.object(engine_app, "router", _FakeRouter()):
        with TestClient(engine_app.app) as client:
            response = client.post("/ingest", json=payload)
            last_response = client.get("/ingest/last")

    assert response.status_code == 200
    assert response.json() == {
        "status": "accepted",
        "raw_bar_id": 777,
        "session_snapshot_id": 55,
        "orb_strategy_decision_id": 91,
        "crt_strategy_decision_id": 92,
        "routing_outcome_id": 93,
        "alert_event_ids": [94],
        "orb_phase": "watch_long_retest",
        "orb_fired": False,
        "crt_phase": "crt_entry_admitted_waiting_progress",
        "crt_fired": True,
        "route_phase": "crt_alert_fired",
        "suppressed": False,
    }
    assert events == [
        ("session", 777),
        ("orb", 777, "eligible_trade_window"),
        ("strategy", 777, 55, "watch_long_retest"),
        ("crt", 777),
        ("strategy", 777, 55, "crt_entry_admitted_waiting_progress"),
        ("router", 777, "watch_long_retest", "crt_entry_admitted_waiting_progress"),
        ("routing", 777, 55, "crt_alert_fired"),
        ("alerts", 777, importlib.import_module("app.schemas").SessionClassification(
            session_day=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")).date(),
            local_ts=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
            in_or_window=False,
            eligible_trade_window=True,
            bar_closed=True,
            session_phase="eligible_trade_window",
            suppression_reason=None,
        ).session_day, "MES", 1),
    ]
    last_bar = last_response.json()["last_bar"]
    assert last_bar["crt_phase"] == "crt_entry_admitted_waiting_progress"
    assert last_bar["route_phase"] == "crt_alert_fired"
    assert last_bar["crt_strategy_decision_id"] == 92
    assert last_bar["routing_outcome_id"] == 93
    assert last_bar["delivery_statuses"] == ["delivered"]
