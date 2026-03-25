import os
import sys

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.orb_schemas import OrbDecision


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
        row.id = 99


@pytest.mark.asyncio
async def test_persist_orb_decision_links_snapshot_and_bar(monkeypatch):
    from datetime import datetime

    import app.repository as repository

    fake_engine = _FakeEngine()
    fake_session = _FakeSession()

    monkeypatch.setattr(repository, "create_async_engine", lambda _: fake_engine)
    monkeypatch.setattr(
        repository,
        "async_sessionmaker",
        lambda *args, **kwargs: (lambda: fake_session),
    )

    decision = OrbDecision(
        strategy_name="ORB",
        phase="building_or",
        fired=False,
        decision_payload={"decision": {"action": "NO TRADE"}},
        created_at=datetime(2026, 3, 24, 8, 30),
    )

    result = await repository.persist_strategy_decision(
        "postgresql+asyncpg://test:test@localhost:5432/test",
        market_bar_id=777,
        session_snapshot_id=55,
        decision=decision,
    )

    row = fake_session.added[0]
    assert row.strategy_name == "ORB"
    assert row.phase == "building_or"
    assert row.fired is False
    assert row.session_snapshot_id == 55
    assert row.market_bar_id == 777
    assert result.strategy_decision_id == 99
    assert fake_engine.disposed is True
