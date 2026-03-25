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


def _post_sequence(instrument: str, sequence: list[dict]) -> None:
    with httpx.Client(timeout=10.0) as client:
        for payload in sequence:
            response = client.post(
                "http://localhost:8001/bars",
                json={"instrument": instrument, **payload},
            )
            assert response.status_code == 202, response.text


def _crt_entry_sequence() -> list[dict]:
    return [
        {"ts": _utc_iso(2026, 3, 25, 8, 46), "open": "105", "high": "110", "low": "100", "close": "105", "vwap": "105", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 9, 0), "open": "105", "high": "106", "low": "104", "close": "105", "vwap": "105", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 9, 2), "open": "106", "high": "111", "low": "102", "close": "109", "vwap": "109", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 0), "open": "109", "high": "110", "low": "108", "close": "109", "vwap": "109", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 2), "open": "103", "high": "103", "low": "102.6", "close": "102.8", "vwap": "102.8", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 4), "open": "102.7", "high": "103", "low": "102.6", "close": "102.8", "vwap": "102.8", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 6), "open": "102.5", "high": "103", "low": "101", "close": "101", "vwap": "101", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 8), "open": "101", "high": "101.2", "low": "100.4", "close": "100.6", "vwap": "100.6", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 10), "open": "100.8", "high": "101.3", "low": "100.2", "close": "100.4", "vwap": "100.4", "major_news": False},
        {"ts": _utc_iso(2026, 3, 25, 10, 12), "open": "100.4", "high": "100.7", "low": "100.1", "close": "100.3", "vwap": "100.3", "major_news": False},
    ]


@pytest.mark.smoke
def test_liveproof_crt_p8b_alert_fires_at_entry_admitted():
    instrument = f"MES-CRTP8B-{uuid.uuid4().hex[:8]}"

    _post_sequence(instrument, _crt_entry_sequence())

    # Assert CRT-P8b alert fired with provisional=true
    alert_rows = _psql(
        f"SELECT e.strategy, e.alert_type, e.provisional, e.dedupe_key, e.instrument "
        f"FROM alert_events e "
        f"WHERE e.instrument = '{instrument}' AND e.strategy = 'CRT-P8b' "
        f"ORDER BY e.id"
    )
    assert alert_rows, f"Expected CRT-P8b alert for instrument {instrument}, found none"

    first_row = alert_rows[0]
    parts = first_row.split("|")
    strategy_val = parts[0]
    provisional_val = parts[2]

    assert strategy_val == "CRT-P8b", f"Expected strategy=CRT-P8b, got: {strategy_val}"
    assert provisional_val == "t", f"Expected provisional=t, got: {provisional_val}"

    # Assert CRT phase is crt_entry_admitted_waiting_progress
    phase_rows = _psql(
        f"SELECT ro.crt_phase "
        f"FROM routing_outcomes ro "
        f"JOIN session_snapshots ss ON ss.id = ro.session_snapshot_id "
        f"JOIN market_bars mb ON mb.id = ss.market_bar_id "
        f"WHERE mb.instrument = '{instrument}' AND ro.crt_phase = 'crt_entry_admitted_waiting_progress'"
    )
    assert phase_rows, (
        f"Expected routing_outcomes row with crt_phase=crt_entry_admitted_waiting_progress "
        f"for instrument {instrument}, found none"
    )

    # Verify no duplicate CRT alerts (exactly 1)
    count_rows = _psql(
        f"SELECT count(*) FROM alert_events "
        f"WHERE instrument = '{instrument}' AND strategy = 'CRT-P8b'"
    )
    assert count_rows, "count query returned no rows"
    assert count_rows[0] == "1", (
        f"Expected exactly 1 CRT-P8b alert (no duplicates), got: {count_rows[0]}"
    )

    # Verify delivery attempt contains provisional label in sent_text
    delivery_rows = _psql(
        f"SELECT replace(replace(d.provider_response->>'sent_text', E'\\n', ' '), E'\\r', ' ') "
        f"FROM alert_delivery_attempts d "
        f"JOIN alert_events e ON e.id = d.alert_event_id "
        f"WHERE e.instrument = '{instrument}' AND e.strategy = 'CRT-P8b'"
    )
    assert delivery_rows, (
        f"Expected delivery attempt for CRT-P8b alert on instrument {instrument}, found none"
    )

    sent_text = delivery_rows[0]
    assert "provisional=true" in sent_text, (
        f"Expected 'provisional=true' in sent_text, got: {sent_text!r}"
    )
    assert "CRT-P8b alert" in sent_text, (
        f"Expected 'CRT-P8b alert' in sent_text, got: {sent_text!r}"
    )
    assert f"instrument={instrument}" in sent_text, (
        f"Expected 'instrument={instrument}' in sent_text, got: {sent_text!r}"
    )
