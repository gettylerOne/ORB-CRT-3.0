from datetime import datetime
import subprocess
import uuid
from zoneinfo import ZoneInfo

import httpx
import pytest


CHICAGO = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")


def _utc_iso(year: int, month: int, day: int, hour: int, minute: int) -> str:
    return (
        datetime(year, month, day, hour, minute, tzinfo=CHICAGO)
        .astimezone(UTC)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _psql(sql: str) -> list[str]:
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "orbcrt",
            "-d",
            "orbcrt_db",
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


def _psql_expect_failure(sql: str) -> None:
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            "orbcrt",
            "-d",
            "orbcrt_db",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0, result.stdout


def _post_sequence(instrument: str, sequence: list[dict]) -> None:
    with httpx.Client(timeout=10.0) as client:
        for payload in sequence:
            response = client.post("http://localhost:8001/bars", json={"instrument": instrument, **payload})
            assert response.status_code == 202, response.text


def _crt_sequence() -> list[dict]:
    return [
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


@pytest.mark.smoke
def test_alert_delivery_stack_proves_direct_delivery_retry_dedupe_and_fk_chain():
    direct_instrument = f"MES-CRT-DLV-{uuid.uuid4().hex[:8]}"
    retry_instrument = f"MES-CRT-RETRY-{uuid.uuid4().hex[:8]}"

    _post_sequence(direct_instrument, _crt_sequence())
    _post_sequence(retry_instrument, _crt_sequence())

    direct_attempts = _psql(
        "SELECT d.delivery_status, replace(replace(d.provider_response->>'sent_text', E'\\n', ' '), E'\\r', ' ') "
        "FROM alert_delivery_attempts d "
        "JOIN alert_events e ON e.id = d.alert_event_id "
        f"WHERE e.instrument = '{direct_instrument}' "
        "ORDER BY d.id;"
    )
    assert any(row.startswith("delivered|") for row in direct_attempts)
    assert any("provisional=true" in row and f"instrument={direct_instrument}" in row for row in direct_attempts)

    retry_initial = _psql(
        "SELECT d.delivery_status "
        "FROM alert_delivery_attempts d "
        "JOIN alert_events e ON e.id = d.alert_event_id "
        f"WHERE e.instrument = '{retry_instrument}' "
        "ORDER BY d.id;"
    )
    assert "retry_pending" in retry_initial

    _psql(
        "UPDATE alert_delivery_attempts "
        "SET attempted_at = attempted_at - interval '60 seconds' "
        "WHERE id IN ("
        "  SELECT d.id "
        "  FROM alert_delivery_attempts d "
        "  JOIN alert_events e ON e.id = d.alert_event_id "
        f"  WHERE e.instrument = '{retry_instrument}' AND d.delivery_status = 'retry_pending'"
        ");"
    )

    with httpx.Client(timeout=10.0) as client:
        response = client.post("http://localhost:8004/run-once")
        assert response.status_code == 200, response.text

    retry_attempts = _psql(
        "SELECT d.attempt_number, d.delivery_status, replace(replace(coalesce(d.provider_response->>'sent_text', ''), E'\\n', ' '), E'\\r', ' ') "
        "FROM alert_delivery_attempts d "
        "JOIN alert_events e ON e.id = d.alert_event_id "
        f"WHERE e.instrument = '{retry_instrument}' "
        "ORDER BY d.id;"
    )
    assert any(row.startswith("1|retry_pending|") for row in retry_attempts)
    assert any(row.startswith("2|delivered|") for row in retry_attempts)

    fk_rows = _psql(
        "SELECT d.id, e.id, e.market_bar_id, m.id "
        "FROM alert_delivery_attempts d "
        "JOIN alert_events e ON e.id = d.alert_event_id "
        "JOIN market_bars m ON m.id = e.market_bar_id "
        f"WHERE e.instrument = '{direct_instrument}' "
        "ORDER BY d.id;"
    )
    assert fk_rows
    assert all(parts.split("|")[2] == parts.split("|")[3] for parts in fk_rows)

    _psql_expect_failure(
        "INSERT INTO alert_events (market_bar_id, alert_id, setup_id, alert_type, strategy, strategy_name, session_day, instrument, direction, entry, stop, target, provisional, qualification_basis, dedupe_key, surfaced_at, created_at) "
        "SELECT market_bar_id, alert_id || '-dup', setup_id || '-dup', alert_type, strategy, strategy_name, session_day, instrument, direction, entry, stop, target, provisional, qualification_basis, dedupe_key, surfaced_at, created_at "
        "FROM alert_events "
        f"WHERE instrument = '{direct_instrument}' "
        "LIMIT 1;"
    )
