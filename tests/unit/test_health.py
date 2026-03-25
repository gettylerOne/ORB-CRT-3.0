"""Unit tests for FastAPI health endpoints (INFRA-04).

Tests prove /health returns 200 {"status": "ok"} and /ready returns 200 or 503
depending on DB connectivity.

No Docker required - SQLAlchemy engine is mocked.
"""

import importlib.util
import os
import sys
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

SERVICES_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "services")
)
INGESTOR_PATH = os.path.join(SERVICES_ROOT, "ingestor")
WORKER_PATH = os.path.join(SERVICES_ROOT, "worker")
INGESTOR_MAIN_PATH = os.path.join(INGESTOR_PATH, "app", "main.py")
WORKER_MAIN_PATH = os.path.join(WORKER_PATH, "app", "main.py")


def _add_path(path: str) -> None:
    absolute_path = os.path.abspath(path)
    if absolute_path not in sys.path:
        sys.path.insert(0, absolute_path)


def _reset_app_modules() -> None:
    for mod in list(sys.modules.keys()):
        if mod == "app" or mod.startswith("app."):
            del sys.modules[mod]


_add_path(INGESTOR_PATH)
_add_path(WORKER_PATH)


@pytest.fixture()
def ingestor_env(monkeypatch):
    """Set required env vars for ingestor tests."""
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(INGESTOR_PATH)
    original_path = sys.path.copy()
    service_paths = {os.path.abspath(INGESTOR_PATH), os.path.abspath(WORKER_PATH)}
    sys.path = [os.path.abspath(INGESTOR_PATH)] + [
        p for p in original_path if os.path.abspath(p) not in service_paths
    ]
    try:
        yield
    finally:
        sys.path = original_path


@pytest.fixture()
def worker_env(monkeypatch):
    """Set required env vars for worker tests."""
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")
    monkeypatch.chdir(WORKER_PATH)
    original_path = sys.path.copy()
    service_paths = {os.path.abspath(INGESTOR_PATH), os.path.abspath(WORKER_PATH)}
    sys.path = [os.path.abspath(WORKER_PATH)] + [
        p for p in original_path if os.path.abspath(p) not in service_paths
    ]
    try:
        yield
    finally:
        sys.path = original_path


def load_app(module_path: str, module_name: str):
    """Load a FastAPI app module under a unique name to avoid package collisions."""
    _reset_app_modules()
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load app module from {module_path}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app


def test_health_returns_ok(ingestor_env):
    """GET /health on ingestor app returns 200 with {"status": "ok"}."""
    from starlette.testclient import TestClient

    app = load_app(INGESTOR_MAIN_PATH, "test_ingestor_main_health")

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_ok_when_db_up(ingestor_env):
    """GET /ready returns 200 when DB connection succeeds."""
    from starlette.testclient import TestClient

    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock(return_value=None)
    mock_conn.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_conn.__aexit__ = AsyncMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn
    mock_engine.dispose = AsyncMock(return_value=None)

    with patch("sqlalchemy.ext.asyncio.create_async_engine", return_value=mock_engine):
        app = load_app(INGESTOR_MAIN_PATH, "test_ingestor_main_ready_up")

        with TestClient(app) as client:
            response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_503_when_db_down(ingestor_env):
    """GET /ready returns 503 when DB connection raises Exception."""
    from starlette.testclient import TestClient

    mock_conn = AsyncMock()
    mock_conn.__aenter__ = AsyncMock(side_effect=Exception("connection refused"))
    mock_conn.__aexit__ = AsyncMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn
    mock_engine.dispose = AsyncMock(return_value=None)

    with patch("sqlalchemy.ext.asyncio.create_async_engine", return_value=mock_engine):
        app = load_app(INGESTOR_MAIN_PATH, "test_ingestor_main_ready_down")

        with TestClient(app) as client:
            response = client.get("/ready")

    assert response.status_code == 503
    body = response.json()
    assert body.get("status") == "error"


def test_worker_ready_no_db(worker_env):
    """GET /ready on worker app returns 200 when DB connectivity succeeds."""
    from starlette.testclient import TestClient

    mock_conn = AsyncMock()
    mock_conn.execute = AsyncMock(return_value=None)
    mock_conn.__aenter__ = AsyncMock(return_value=mock_conn)
    mock_conn.__aexit__ = AsyncMock(return_value=False)

    mock_engine = MagicMock()
    mock_engine.connect.return_value = mock_conn
    mock_engine.dispose = AsyncMock(return_value=None)

    with patch("sqlalchemy.ext.asyncio.create_async_engine", return_value=mock_engine):
        worker_app = load_app(WORKER_MAIN_PATH, "test_worker_main_ready")

        with TestClient(worker_app) as client:
            response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
