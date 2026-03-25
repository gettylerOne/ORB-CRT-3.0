import importlib
import os
import sys
from unittest.mock import AsyncMock
from unittest.mock import patch


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SERVICES_ROOT = os.path.join(WORKSPACE_ROOT, "services")
ENGINE_PATH = os.path.join(SERVICES_ROOT, "engine")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


def _load_engine(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(ENGINE_PATH)

    original_path = sys.path.copy()
    sys.path = [os.path.abspath(ENGINE_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(ENGINE_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    module = importlib.import_module("app.main")
    return module, original_path


def test_engine_forwards_only_surfaced_alerts(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from starlette.testclient import TestClient

    engine_app, original_path = _load_engine(monkeypatch)
    try:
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
        session_result = importlib.import_module("app.schemas").PersistedSessionSnapshot(session_snapshot_id=55)
        strategy_result = importlib.import_module("app.orb_schemas").PersistedStrategyDecision(strategy_decision_id=91)
        strategy_result_crt = importlib.import_module("app.crt_schemas").PersistedStrategyDecision(strategy_decision_id=92)
        routing_result = importlib.import_module("app.router_schemas").PersistedRoutingOutcome(routing_outcome_id=93)
        alert_event = importlib.import_module("app.router_schemas").PersistedAlertEvent(alert_event_id=94)
        crt_decision = importlib.import_module("app.crt_schemas").CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_entry_admitted_waiting_progress",
            fired=True,
            decision_payload={"decision": {"provisional": True}, "raw_result": {}},
            created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
            alert_id="crt-1",
            alert_text="crt fired",
        )
        orb_decision = importlib.import_module("app.orb_schemas").OrbDecision(
            strategy_name="ORB",
            phase="no_breakout",
            fired=False,
            decision_payload={"raw_result": {"phase": "no_breakout", "decision": {"action": "NO TRADE"}}},
            created_at=datetime(2026, 3, 24, 8, 45, tzinfo=ZoneInfo("America/Chicago")),
        )
        routing_decision = importlib.import_module("app.router_schemas").RouterDecision(
            orb_eligible=True,
            crt_eligible=True,
            orb_phase="no_breakout",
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
                return orb_decision

        class _FakeCrtEngine:
            def on_bar(self, incoming_payload):
                return crt_decision

        class _FakeRouter:
            def route(self, incoming_payload, classification, orb_in, crt_in):
                return routing_decision

        with patch.object(engine_app, "persist_session_snapshot", AsyncMock(return_value=session_result)), patch.object(
            engine_app, "persist_strategy_decision", AsyncMock(side_effect=[strategy_result, strategy_result_crt])
        ), patch.object(
            engine_app, "persist_routing_outcome", AsyncMock(return_value=routing_result)
        ), patch.object(
            engine_app, "persist_alert_events", AsyncMock(return_value=[alert_event])
        ), patch.object(
            engine_app, "forward_surfaced_alerts", AsyncMock(return_value=[])
        ) as forward_mock, patch.object(
            engine_app, "get_orb_engine", return_value=_FakeOrbEngine()
        ), patch.object(
            engine_app, "get_crt_engine", return_value=_FakeCrtEngine()
        ), patch.object(
            engine_app, "router", _FakeRouter()
        ):
            with TestClient(engine_app.app) as client:
                response = client.post("/ingest", json=payload)

        assert response.status_code == 200
        assert forward_mock.await_count == 1
        delivery_request = forward_mock.await_args.args[1][0]
        assert delivery_request.alert_event_id == 94
        assert delivery_request.instrument == "MES"
        assert delivery_request.alert_id == "crt-1"
    finally:
        _reset_app_modules()
        sys.path = original_path


def test_engine_does_not_forward_when_no_alerts(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from starlette.testclient import TestClient

    engine_app, original_path = _load_engine(monkeypatch)
    try:
        payload = {
            "raw_bar_id": 778,
            "instrument": "MES",
            "ts": "2026-03-24T13:46:00Z",
            "open": "6000.25",
            "high": "6001.50",
            "low": "5999.75",
            "close": "6001.00",
            "vwap": "6000.80",
            "major_news": False,
        }
        session_result = importlib.import_module("app.schemas").PersistedSessionSnapshot(session_snapshot_id=56)
        strategy_result = importlib.import_module("app.orb_schemas").PersistedStrategyDecision(strategy_decision_id=95)
        strategy_result_crt = importlib.import_module("app.crt_schemas").PersistedStrategyDecision(strategy_decision_id=96)
        routing_result = importlib.import_module("app.router_schemas").PersistedRoutingOutcome(routing_outcome_id=97)
        orb_decision = importlib.import_module("app.orb_schemas").OrbDecision(
            strategy_name="ORB",
            phase="no_breakout",
            fired=False,
            decision_payload={"raw_result": {"phase": "no_breakout", "decision": {"action": "NO TRADE"}}},
            created_at=datetime(2026, 3, 24, 8, 46, tzinfo=ZoneInfo("America/Chicago")),
        )
        crt_decision = importlib.import_module("app.crt_schemas").CrtDecision(
            strategy_name="CRT-P8b",
            phase="crt_trigger_not_ready",
            fired=False,
            decision_payload={"decision": {"reasons": ["crt_trigger_not_ready"]}, "raw_result": {}},
            created_at=datetime(2026, 3, 24, 8, 46, tzinfo=ZoneInfo("America/Chicago")),
        )
        routing_decision = importlib.import_module("app.router_schemas").RouterDecision(
            orb_eligible=True,
            crt_eligible=True,
            orb_phase="no_breakout",
            crt_phase="crt_trigger_not_ready",
            route_phase="eligible_trade_window_no_alert",
            surfaced_alerts=[],
            created_at=datetime(2026, 3, 24, 8, 46, tzinfo=ZoneInfo("America/Chicago")),
        )

        class _FakeOrbEngine:
            def on_bar(self, incoming_payload, classification):
                return orb_decision

        class _FakeCrtEngine:
            def on_bar(self, incoming_payload):
                return crt_decision

        class _FakeRouter:
            def route(self, incoming_payload, classification, orb_in, crt_in):
                return routing_decision

        with patch.object(engine_app, "persist_session_snapshot", AsyncMock(return_value=session_result)), patch.object(
            engine_app, "persist_strategy_decision", AsyncMock(side_effect=[strategy_result, strategy_result_crt])
        ), patch.object(
            engine_app, "persist_routing_outcome", AsyncMock(return_value=routing_result)
        ), patch.object(
            engine_app, "persist_alert_events", AsyncMock(return_value=[])
        ), patch.object(
            engine_app, "forward_surfaced_alerts", AsyncMock(return_value=[])
        ) as forward_mock, patch.object(
            engine_app, "get_orb_engine", return_value=_FakeOrbEngine()
        ), patch.object(
            engine_app, "get_crt_engine", return_value=_FakeCrtEngine()
        ), patch.object(
            engine_app, "router", _FakeRouter()
        ):
            with TestClient(engine_app.app) as client:
                response = client.post("/ingest", json=payload)

        assert response.status_code == 200
        forward_mock.assert_awaited_once()
        assert forward_mock.await_args.args[1] == []
    finally:
        _reset_app_modules()
        sys.path = original_path
