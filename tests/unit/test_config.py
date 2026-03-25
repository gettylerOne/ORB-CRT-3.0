"""Unit tests for config validation (INFRA-03).

Tests prove that missing required env vars raise pydantic ValidationError at
instantiation time, and that valid env produces correct Settings values.

No Docker required - all tests are self-contained.
"""

import importlib.util
import os
import sys
import types

import pydantic
import pytest

# Add services/ingestor to sys.path so `from app.config import Settings` works
INGESTOR_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "services", "ingestor"
)
sys.path.insert(0, os.path.abspath(INGESTOR_PATH))
CONFIG_PATH = os.path.abspath(os.path.join(INGESTOR_PATH, "app", "config.py"))


@pytest.fixture(autouse=True)
def ingestor_cwd(monkeypatch):
    monkeypatch.chdir(os.path.abspath(INGESTOR_PATH))


def load_config_module() -> types.ModuleType:
    """Load the ingestor config module under a unique name."""
    module_name = "test_ingestor_config"
    spec = importlib.util.spec_from_file_location(module_name, CONFIG_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load config module from {CONFIG_PATH}")

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_missing_database_url_raises(monkeypatch):
    """Instantiating Settings without DATABASE_URL raises ValidationError."""
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")

    Settings = load_config_module().Settings
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(pydantic.ValidationError) as exc_info:
        Settings(_env_file=None)

    errors = exc_info.value.errors()
    field_names = [e["loc"][0] for e in errors]
    assert "database_url" in field_names


def test_missing_env_profile_raises(monkeypatch):
    """Instantiating Settings without ENV_PROFILE raises ValidationError."""
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test"
    )
    monkeypatch.setenv("ENV_PROFILE", "test")

    Settings = load_config_module().Settings
    monkeypatch.delenv("ENV_PROFILE", raising=False)

    with pytest.raises(pydantic.ValidationError) as exc_info:
        Settings(_env_file=None)

    errors = exc_info.value.errors()
    field_names = [e["loc"][0] for e in errors]
    assert "env_profile" in field_names


def test_valid_env_loads(monkeypatch):
    """Instantiating Settings with all required vars succeeds and values match."""
    db_url = "postgresql+asyncpg://test:test@localhost:5432/test"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ENV_PROFILE", "test")

    Settings = load_config_module().Settings

    settings = Settings(_env_file=None)
    assert settings.database_url == db_url
    assert settings.env_profile == "test"
    assert settings.log_level == "INFO"
    assert settings.service_name == "ingestor"
