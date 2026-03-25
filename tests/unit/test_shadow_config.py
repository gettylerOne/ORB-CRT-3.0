"""Tests for shadow Docker Compose configuration enforcement."""
import os

import yaml


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SHADOW_COMPOSE_PATH = os.path.join(WORKSPACE_ROOT, "docker-compose.shadow.yml")


def _load_shadow_compose() -> dict:
    with open(SHADOW_COMPOSE_PATH, "r") as f:
        return yaml.safe_load(f)


def test_shadow_compose_is_valid_yaml():
    """docker-compose.shadow.yml is valid YAML."""
    data = _load_shadow_compose()
    assert isinstance(data, dict)


def test_shadow_engine_service_exists():
    """shadow-engine service is defined."""
    data = _load_shadow_compose()
    assert "shadow-engine" in data["services"]


def test_shadow_alerter_service_exists():
    """shadow-alerter service is defined."""
    data = _load_shadow_compose()
    assert "shadow-alerter" in data["services"]


def test_shadow_engine_env_profile():
    """shadow-engine has ENV_PROFILE=shadow in environment block."""
    data = _load_shadow_compose()
    env = data["services"]["shadow-engine"]["environment"]
    assert env.get("ENV_PROFILE") == "shadow"


def test_shadow_alerter_telegram_mode_stub():
    """shadow-alerter has TELEGRAM_MODE=stub in environment block."""
    data = _load_shadow_compose()
    env = data["services"]["shadow-alerter"]["environment"]
    assert env.get("TELEGRAM_MODE") == "stub"


def test_shadow_alerter_telegram_bot_token_empty():
    """shadow-alerter has TELEGRAM_BOT_TOKEN='' (empty) to prevent accidental sends."""
    data = _load_shadow_compose()
    env = data["services"]["shadow-alerter"]["environment"]
    assert "TELEGRAM_BOT_TOKEN" in env
    assert env.get("TELEGRAM_BOT_TOKEN") == "" or env.get("TELEGRAM_BOT_TOKEN") is None


def test_shadow_alerter_env_profile():
    """shadow-alerter has ENV_PROFILE=shadow."""
    data = _load_shadow_compose()
    env = data["services"]["shadow-alerter"]["environment"]
    assert env.get("ENV_PROFILE") == "shadow"


def test_shadow_engine_depends_on_postgres():
    """shadow-engine depends on postgres with healthy condition."""
    data = _load_shadow_compose()
    depends = data["services"]["shadow-engine"]["depends_on"]
    assert "postgres" in depends
    assert depends["postgres"]["condition"] == "service_healthy"


def test_shadow_engine_depends_on_migrations():
    """shadow-engine depends on migrations with completed_successfully condition."""
    data = _load_shadow_compose()
    depends = data["services"]["shadow-engine"]["depends_on"]
    assert "migrations" in depends
    assert depends["migrations"]["condition"] == "service_completed_successfully"


def test_shadow_alerter_depends_on_postgres():
    """shadow-alerter depends on postgres with healthy condition."""
    data = _load_shadow_compose()
    depends = data["services"]["shadow-alerter"]["depends_on"]
    assert "postgres" in depends
    assert depends["postgres"]["condition"] == "service_healthy"


def test_shadow_alerter_depends_on_migrations():
    """shadow-alerter depends on migrations with completed_successfully condition."""
    data = _load_shadow_compose()
    depends = data["services"]["shadow-alerter"]["depends_on"]
    assert "migrations" in depends
    assert depends["migrations"]["condition"] == "service_completed_successfully"
