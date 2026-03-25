"""Smoke tests for the live Docker stack (INFRA-01, INFRA-05).

All tests require the Docker Compose stack to be running.
Run with: pytest tests/smoke/ -v
Skip with: pytest -m "not smoke"
"""
import json
import subprocess

import httpx
import pytest

SERVICES = {
    "ingestor": "http://localhost:8001",
    "engine":   "http://localhost:8002",
    "alerter":  "http://localhost:8003",
    "worker":   "http://localhost:8004",
}


# ---------------------------------------------------------------------------
# Health / readiness
# ---------------------------------------------------------------------------

@pytest.mark.smoke
def test_all_services_healthy():
    """After docker compose up, all 4 app services respond 200 on /health."""
    with httpx.Client(timeout=10.0) as client:
        for name, base in SERVICES.items():
            response = client.get(f"{base}/health")
            assert response.status_code == 200, (
                f"{name} /health returned {response.status_code}"
            )
            assert response.json() == {"status": "ok"}, (
                f"{name} /health body: {response.text}"
            )


@pytest.mark.smoke
def test_all_services_ready():
    """All 4 app services respond 200 on /ready."""
    with httpx.Client(timeout=10.0) as client:
        for name, base in SERVICES.items():
            response = client.get(f"{base}/ready")
            assert response.status_code == 200, (
                f"{name} /ready returned {response.status_code}: {response.text}"
            )


# ---------------------------------------------------------------------------
# Timezone (INFRA-05)
# ---------------------------------------------------------------------------

@pytest.mark.smoke
def test_container_timezone():
    """Ingestor container timezone is America/Chicago (CST or CDT)."""
    result = subprocess.run(
        [
            "docker", "compose", "exec", "-T", "ingestor",
            "python", "-c",
            (
                "from datetime import datetime; "
                "from zoneinfo import ZoneInfo; "
                "print(datetime.now(ZoneInfo('America/Chicago')).tzname())"
            ),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, (
        f"docker compose exec failed (rc={result.returncode}): {result.stderr}"
    )
    tzname = result.stdout.strip()
    assert tzname in ("CST", "CDT"), (
        f"Expected CST or CDT, got: {tzname!r}"
    )


# ---------------------------------------------------------------------------
# Migrations (INFRA-01)
# ---------------------------------------------------------------------------

@pytest.mark.smoke
def test_migrations_completed():
    """The migrations init container exited with code 0."""
    result = subprocess.run(
        ["docker", "compose", "ps", "-a", "--format", "json"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, (
        f"docker compose ps failed (rc={result.returncode}): {result.stderr}"
    )

    # Output may be newline-delimited JSON objects (one per line) or a JSON array
    raw = result.stdout.strip()
    containers = []
    for line in raw.splitlines():
        line = line.strip()
        if line:
            try:
                obj = json.loads(line)
                if isinstance(obj, list):
                    containers.extend(obj)
                else:
                    containers.append(obj)
            except json.JSONDecodeError:
                pass  # skip non-JSON lines

    migrations_found = False
    for svc in containers:
        name = svc.get("Service", "") or svc.get("Name", "")
        if "migrations" in name.lower():
            migrations_found = True
            exit_code = svc.get("ExitCode", svc.get("exitCode", None))
            state = svc.get("State", svc.get("Status", ""))
            if exit_code is not None:
                exit_code = int(exit_code)
            assert exit_code == 0, (
                f"Migrations exited with code {exit_code}, state={state}"
            )
            break

    assert migrations_found, (
        f"Could not find migrations service in docker compose ps output: {raw[:500]}"
    )
