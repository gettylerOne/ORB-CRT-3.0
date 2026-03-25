from datetime import datetime
from pathlib import Path
import subprocess
import uuid
from zoneinfo import ZoneInfo

import httpx
import pytest


CHICAGO = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


def _env_value(name: str, default: str) -> str:
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            if not line or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == name:
                return value.strip()
    return default


def _utc_iso(year: int, month: int, day: int, hour: int, minute: int) -> str:
    return (
        datetime(year, month, day, hour, minute, tzinfo=CHICAGO)
        .astimezone(UTC)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _psql(sql: str) -> list[str]:
    postgres_user = _env_value("POSTGRES_USER", "postgres")
    postgres_db = _env_value("POSTGRES_DB", "postgres")
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            postgres_user,
            "-d",
            postgres_db,
            "-t",
            "-A",
            "-F",
            "|",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _count_market_bars_by_ts(ts: str) -> int:
    rows = _psql(f"SELECT count(*) FROM market_bars WHERE ts = '{ts}';")
    return int(rows[0]) if rows else 0


def _require_force_retry_substring(instrument: str) -> None:
    configured = _env_value("TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING", "")
    assert configured, (
        "Worker retry live-proof requires TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING to be set in .env "
        f"for instrument {instrument}."
    )
    assert configured in instrument, (
        "Worker retry live-proof instrument does not match TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING: "
        f"configured={configured!r}, instrument={instrument!r}"
    )


@pytest.mark.smoke
def test_liveproof_duplicate_tradingview_resend_rejected():
    """Prove that a duplicate TradingView webhook resend is rejected with 409
    and exactly one market_bars row is persisted for the given timestamp."""
    # Use a unique timestamp so this test run is isolated from all others
    unique_hex = uuid.uuid4().hex[:12]
    # Pick a timestamp unlikely to collide with other test runs
    unique_ts = (
        f"2026-03-25T{(int(unique_hex[:2], 16) % 12) + 8:02d}:"
        f"{int(unique_hex[2:4], 16) % 60:02d}:"
        f"{int(unique_hex[4:6], 16) % 60:02d}Z"
    )

    tv_payload = {
        "symbol": "MES1!",
        "open": 6000.25,
        "high": 6001.50,
        "low": 5999.75,
        "close": 6001.00,
        "vwap": 6000.80,
        "major_news": "false",
        "ts": unique_ts,
    }

    with httpx.Client(timeout=10.0) as client:
        first = client.post("http://localhost:8001/bars/tradingview", json=tv_payload)
        second = client.post("http://localhost:8001/bars/tradingview", json=tv_payload)

    # First send: accepted
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "accepted"

    # Second send (identical payload): duplicate rejected
    assert second.status_code == 409, second.text
    assert second.json()["status"] == "duplicate"

    # DB proof: exactly one market_bars row for this timestamp
    count = _count_market_bars_by_ts(unique_ts)
    assert count == 1, f"Expected 1 market_bars row for ts={unique_ts}, got {count}"


@pytest.mark.smoke
def test_liveproof_worker_retry_after_forced_failure():
    """Prove that a worker retry picks up a retry_pending delivery attempt
    and retries it to delivered status.

    The live stack must set TELEGRAM_FORCE_RETRY_INSTRUMENT_SUBSTRING so a
    matching instrument forces attempt 1 into retry_pending. After time-shifting
    the attempt backward to satisfy the backoff window, the worker /run-once
    endpoint retries it and produces a delivered attempt_number=2 row.
    """
    instrument = f"MES-RETRY-{uuid.uuid4().hex[:8]}"
    _require_force_retry_substring(instrument)

    # Build a CRT-triggering bar sequence for this instrument
    sequence = [
        {"ts": _utc_iso(2026, 3, 24, 8, 46), "open": "105", "high": "110", "low": "100", "close": "105", "vwap": "105", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 9, 0), "open": "105", "high": "106", "low": "104", "close": "105", "vwap": "105", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 9, 2), "open": "106", "high": "111", "low": "102", "close": "109", "vwap": "109", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 0), "open": "109", "high": "110", "low": "108", "close": "109", "vwap": "109", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 2), "open": "103", "high": "103", "low": "102.6", "close": "102.8", "vwap": "102.8", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 4), "open": "102.7", "high": "103", "low": "102.6", "close": "102.8", "vwap": "102.8", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 6), "open": "102.5", "high": "103", "low": "101", "close": "101", "vwap": "101", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 8), "open": "101", "high": "101.2", "low": "100.4", "close": "100.6", "vwap": "100.6", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 10), "open": "100.8", "high": "101.3", "low": "100.2", "close": "100.4", "vwap": "100.4", "major_news": False},
        {"ts": _utc_iso(2026, 3, 24, 10, 12), "open": "100.4", "high": "100.7", "low": "100.1", "close": "100.3", "vwap": "100.3", "major_news": False},
    ]

    with httpx.Client(timeout=10.0) as client:
        for bar in sequence:
            response = client.post(
                "http://localhost:8001/bars",
                json={"instrument": instrument, **bar},
            )
            assert response.status_code == 202, response.text

    # Verify initial delivery attempt is retry_pending (stub failure triggered by RETRY in instrument)
    initial_attempts = _psql(
        "SELECT d.delivery_status "
        "FROM alert_delivery_attempts d "
        "JOIN alert_events e ON e.id = d.alert_event_id "
        f"WHERE e.instrument = '{instrument}' "
        "ORDER BY d.id;"
    )
    assert initial_attempts, f"No delivery attempts found for instrument={instrument}"
    assert "retry_pending" in initial_attempts, (
        f"Expected at least one retry_pending attempt, got: {initial_attempts}"
    )

    # Time-shift the retry_pending attempt backward so the worker's backoff window is satisfied
    _psql(
        "UPDATE alert_delivery_attempts "
        "SET attempted_at = attempted_at - interval '60 seconds' "
        "WHERE id IN ("
        "  SELECT d.id "
        "  FROM alert_delivery_attempts d "
        "  JOIN alert_events e ON e.id = d.alert_event_id "
        f"  WHERE e.instrument = '{instrument}' AND d.delivery_status = 'retry_pending'"
        ");"
    )

    # Trigger worker retry
    with httpx.Client(timeout=10.0) as client:
        response = client.post("http://localhost:8004/run-once")
        assert response.status_code == 200, response.text

    # Verify retry succeeded: attempt_number=1 stays retry_pending, attempt_number=2 is delivered
    retry_attempts = _psql(
        "SELECT d.attempt_number, d.delivery_status "
        "FROM alert_delivery_attempts d "
        "JOIN alert_events e ON e.id = d.alert_event_id "
        f"WHERE e.instrument = '{instrument}' "
        "ORDER BY d.id;"
    )
    assert any(row.startswith("1|retry_pending") for row in retry_attempts), (
        f"Expected attempt_number=1 with retry_pending, got: {retry_attempts}"
    )
    assert any("delivered" in row and row.startswith("2|") for row in retry_attempts), (
        f"Expected attempt_number=2 with delivery_status='delivered', got: {retry_attempts}"
    )
