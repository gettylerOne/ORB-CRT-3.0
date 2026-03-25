from datetime import date
from datetime import datetime
from decimal import Decimal
import importlib
import os
import sys
from zoneinfo import ZoneInfo

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
CHICAGO = ZoneInfo("America/Chicago")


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
async def test_persist_alert_event_records_surfaced_alert(monkeypatch):
    monkeypatch.chdir(ENGINE_PATH)
    original_path = sys.path.copy()
    sys.path = [os.path.abspath(ENGINE_PATH), os.path.abspath(WORKSPACE_ROOT)] + [
        p for p in original_path if os.path.abspath(p) not in {os.path.abspath(ENGINE_PATH), os.path.abspath(WORKSPACE_ROOT)}
    ]
    _reset_app_modules()
    try:
        repository = importlib.import_module("app.repository")
        persist_alert_events = repository.persist_alert_events
        SurfacedAlert = importlib.import_module("app.router_schemas").SurfacedAlert

        fake_engine = _FakeEngine()
        fake_session = _FakeSession()
        monkeypatch.setattr(repository, "create_async_engine", lambda _: fake_engine)
        monkeypatch.setattr(repository, "async_sessionmaker", lambda *args, **kwargs: (lambda: fake_session))

        alerts = [
            SurfacedAlert(
                strategy="CRT-P8b",
                strategy_name="CRT-P8b",
                alert_id="crt-1",
                alert_text="crt fired",
                provisional=True,
                precedence=2,
                direction="SHORT",
                entry=Decimal("100"),
                stop=Decimal("101"),
                target=Decimal("98"),
                qualification_basis="entry_admitted",
                setup_id="crt-1",
                surfaced_at=datetime(2026, 3, 24, 8, 50, tzinfo=CHICAGO),
                source_phase="crt_entry_admitted_waiting_progress",
                decision_payload={},
            )
        ]

        result = await persist_alert_events(
            "postgresql+asyncpg://test:test@localhost:5432/test",
            alerts,
            777,
            date(2026, 3, 24),
            "MES",
        )

        row = fake_session.added[0]
        assert row.market_bar_id == 777
        assert row.alert_id == "crt-1"
        assert row.strategy == "CRT-P8b"
        assert row.instrument == "MES"
        assert row.direction == "SHORT"
        assert result[0].alert_event_id == 1
        assert fake_engine.disposed is True
    finally:
        _reset_app_modules()
        sys.path = original_path
