import importlib
import os
import sys

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ALERTER_PATH = os.path.join(WORKSPACE_ROOT, "services", "alerter")


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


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
        row.id = len(self.added)


@pytest.mark.asyncio
async def test_persist_delivery_attempt_records_provider_response(monkeypatch):
    monkeypatch.chdir(ALERTER_PATH)
    original_path = sys.path.copy()
    sys.path = [os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(ALERTER_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    try:
        repository = importlib.import_module("app.repository")
        fake_engine = _FakeEngine()
        fake_session = _FakeSession()
        monkeypatch.setattr(repository, "create_async_engine", lambda _: fake_engine)
        monkeypatch.setattr(repository, "async_sessionmaker", lambda *args, **kwargs: (lambda: fake_session))

        result = await repository.persist_delivery_attempt(
            "postgresql+asyncpg://test:test@localhost:5432/test",
            55,
            1,
            "delivered",
            {"ok": True, "message_id": "stub-1"},
        )

        row = fake_session.added[0]
        assert row.alert_event_id == 55
        assert row.attempt_number == 1
        assert row.delivery_status == "delivered"
        assert row.provider_response == {"ok": True, "message_id": "stub-1"}
        assert result.delivery_attempt_id == 1
        assert result.delivery_status == "delivered"
        assert fake_engine.disposed is True
    finally:
        _reset_app_modules()
        sys.path = original_path
