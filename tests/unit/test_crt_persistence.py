import os
import sys

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.crt_schemas import CrtDecision
from app.repository import persist_strategy_decision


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
        row.id = 199


@pytest.mark.asyncio
async def test_persist_crt_decision_links_snapshot_and_bar(monkeypatch):
    from datetime import datetime

    import app.repository as repository

    fake_engine = _FakeEngine()
    fake_session = _FakeSession()

    monkeypatch.setattr(repository, "create_async_engine", lambda _: fake_engine)
    monkeypatch.setattr(repository, "async_sessionmaker", lambda *args, **kwargs: (lambda: fake_session))

    decision = CrtDecision(
        strategy_name="CRT-P8b",
        phase="crt_trigger_not_ready",
        fired=False,
        decision_payload={"decision": {"reasons": ["crt_trigger_not_ready"]}, "raw_result": {}},
        created_at=datetime(2026, 3, 24, 8, 30),
    )

    result = await persist_strategy_decision(
        "postgresql+asyncpg://test:test@localhost:5432/test",
        market_bar_id=777,
        session_snapshot_id=55,
        decision=decision,
    )

    row = fake_session.added[0]
    assert row.strategy_name == "CRT-P8b"
    assert row.phase == "crt_trigger_not_ready"
    assert row.session_snapshot_id == 55
    assert row.market_bar_id == 777
    assert result.strategy_decision_id == 199
    assert fake_engine.disposed is True
