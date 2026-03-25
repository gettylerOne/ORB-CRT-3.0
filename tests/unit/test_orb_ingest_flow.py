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
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ENGINE_PATH)

    original_path = sys.path.copy()
    engine_path = os.path.abspath(ENGINE_PATH)
    workspace_root = os.path.abspath(WORKSPACE_ROOT)
    sys.path = [engine_path, workspace_root] + [
        p
        for p in original_path
        if os.path.abspath(p) not in {engine_path, workspace_root}
    ]

    _reset_app_modules()
    try:
        module = importlib.import_module("app.main")
        yield module
    finally:
        _reset_app_modules()
        sys.path = original_path


def test_ingest_orders_session_orb_and_persistence(engine_app):
    from datetime import date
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
    session_result = importlib.import_module("app.schemas").PersistedSessionSnapshot(
        session_snapshot_id=55
    )
    strategy_result = importlib.import_module("app.orb_schemas").PersistedStrategyDecision(
        strategy_decision_id=91
    )
    strategy_result_crt = importlib.import_module("app.crt_schemas").PersistedStrategyDecision(
        strategy_decision_id=92
    )
    routing_result = importlib.import_module("app.router_schemas").PersistedRoutingOutcome(
        routing_outcome_id=93
    )
    decision = importlib.import_module("app.orb_schemas").OrbDecision(
        strategy_name="ORB",
        phase="no_breakout",
        fired=False,
        decision_payload={
            "raw_result": {
                "phase": "no_breakout",
                "decision": {
                    "action": "NO TRADE",
                    "grade": None,
                    "direction": None,
                    "reasons": ["no_breakout"],
                },
            }
        },
        created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
    )
    crt_decision = importlib.import_module("app.crt_schemas").CrtDecision(
        strategy_name="CRT-P8b",
        phase="crt_trigger_not_ready",
        fired=False,
        decision_payload={"decision": {"reasons": ["crt_trigger_not_ready"]}, "raw_result": {}},
        created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
    )
    routing_decision = importlib.import_module("app.router_schemas").RouterDecision(
        orb_eligible=True,
        crt_eligible=True,
        orb_phase="no_breakout",
        crt_phase="crt_trigger_not_ready",
        route_phase="eligible_trade_window_no_alert",
        surfaced_alerts=[],
        created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
    )

    class _FakeEngine:
        def on_bar(self, incoming_payload, classification):
            events.append(("orb", incoming_payload.raw_bar_id, classification.session_phase))
            return decision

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
        decision_arg = args[3]
        events.append(("strategy", args[1], args[2], decision_arg.phase))
        return strategy_result if decision_arg.strategy_name == "ORB" else strategy_result_crt

    async def _persist_routing(*args):
        events.append(("routing", args[1], args[2], args[3].route_phase))
        return routing_result

    async def _persist_alerts(*args):
        events.append(("alerts", args[2], args[3], args[4], len(args[1])))
        return []

    with patch.object(engine_app, "persist_session_snapshot", AsyncMock(side_effect=_persist_session)), patch.object(
        engine_app, "persist_strategy_decision", AsyncMock(side_effect=_persist_strategy)
    ), patch.object(engine_app, "persist_routing_outcome", AsyncMock(side_effect=_persist_routing)), patch.object(
        engine_app, "persist_alert_events", AsyncMock(side_effect=_persist_alerts)
    ), patch.object(
        engine_app, "forward_surfaced_alerts", AsyncMock(return_value=[])
    ), patch.object(engine_app, "get_orb_engine", return_value=_FakeEngine()), patch.object(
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
        "alert_event_ids": [],
        "orb_phase": "no_breakout",
        "orb_fired": False,
        "crt_phase": "crt_trigger_not_ready",
        "crt_fired": False,
        "route_phase": "eligible_trade_window_no_alert",
        "suppressed": False,
    }
    assert events == [
        ("session", 777),
        ("orb", 777, "eligible_trade_window"),
        ("strategy", 777, 55, "no_breakout"),
        ("crt", 777),
        ("strategy", 777, 55, "crt_trigger_not_ready"),
        ("router", 777, "no_breakout", "crt_trigger_not_ready"),
        ("routing", 777, 55, "eligible_trade_window_no_alert"),
        ("alerts", 777, date(2026, 3, 24), "MES", 0),
    ]
    last_bar = last_response.json()["last_bar"]
    assert last_bar["orb_phase"] == "no_breakout"
    assert last_bar["orb_fired"] is False
    assert last_bar["orb_strategy_decision_id"] == 91
    assert last_bar["crt_strategy_decision_id"] == 92
    assert last_bar["route_phase"] == "eligible_trade_window_no_alert"
    assert last_bar["delivery_statuses"] == []
