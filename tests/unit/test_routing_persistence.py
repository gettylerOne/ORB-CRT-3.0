import os
import sys

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.repository import persist_routing_outcome
from app.router_schemas import RouterDecision


class _FakeEngine:
    def __init__(self):
        self.disposed = False

    async def dispose(self):
        self.disposed = True


class _FakeSession:
    def __init__(self):
        self.added = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        return None

    async def refresh(self, row):
        row.id = 77


@pytest.mark.asyncio
async def test_persist_routing_outcome_links_snapshot_and_bar(monkeypatch):
    from datetime import datetime

    import app.repository as repository

    fake_engine = _FakeEngine()
    fake_session = _FakeSession()
    monkeypatch.setattr(repository, "create_async_engine", lambda _: fake_engine)
    monkeypatch.setattr(repository, "async_sessionmaker", lambda *args, **kwargs: (lambda: fake_session))

    decision = RouterDecision(
        orb_eligible=True,
        crt_eligible=True,
        orb_phase="watch_long_retest",
        crt_phase="crt_trigger_not_ready",
        route_phase="eligible_trade_window_no_alert",
        surfaced_alerts=[],
        created_at=datetime(2026, 3, 24, 8, 50),
    )

    result = await persist_routing_outcome("postgresql+asyncpg://test:test@localhost:5432/test", 777, 55, decision)

    row = fake_session.added[0]
    assert row.orb_eligible is True
    assert row.crt_eligible is True
    assert row.route_phase == "eligible_trade_window_no_alert"
    assert row.session_snapshot_id == 55
    assert row.market_bar_id == 777
    assert result.routing_outcome_id == 77
    assert fake_engine.disposed is True
