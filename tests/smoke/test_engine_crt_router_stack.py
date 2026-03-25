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


def _post_sequence(instrument: str, sequence: list[dict]) -> None:
    with httpx.Client(timeout=10.0) as client:
        for payload in sequence:
            response = client.post("http://localhost:8001/bars", json={"instrument": instrument, **payload})
            assert response.status_code == 202, response.text


@pytest.mark.smoke
def test_engine_stack_blocks_crt_off_hours_and_during_or_window():
    off_hours_instrument = f"MES-CRT-OFF-{uuid.uuid4().hex[:8]}"
    or_window_instrument = f"MES-CRT-OR-{uuid.uuid4().hex[:8]}"

    _post_sequence(
        off_hours_instrument,
        [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 20),
                "open": "100",
                "high": "101",
                "low": "99",
                "close": "100",
                "vwap": "100",
                "major_news": False,
            }
        ],
    )
    _post_sequence(
        or_window_instrument,
        [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 30),
                "open": "100",
                "high": "101",
                "low": "99",
                "close": "100",
                "vwap": "100",
                "major_news": False,
            }
        ],
    )

    off_hours_rows = _psql(
        "SELECT s.phase, r.crt_eligible, r.route_phase "
        "FROM strategy_decisions s "
        "JOIN market_bars m ON m.id = s.market_bar_id "
        "JOIN routing_outcomes r ON r.market_bar_id = m.id "
        f"WHERE m.instrument = '{off_hours_instrument}' AND s.strategy_name = 'CRT-P8b' "
        "ORDER BY s.id;"
    )
    assert off_hours_rows == ["crt_not_eligible|f|outside_eligible_trade_window"]

    or_window_rows = _psql(
        "SELECT s.phase, r.crt_eligible, r.route_phase "
        "FROM strategy_decisions s "
        "JOIN market_bars m ON m.id = s.market_bar_id "
        "JOIN routing_outcomes r ON r.market_bar_id = m.id "
        f"WHERE m.instrument = '{or_window_instrument}' AND s.strategy_name = 'CRT-P8b' "
        "ORDER BY s.id;"
    )
    assert or_window_rows == ["crt_not_eligible|f|outside_eligible_trade_window"]


@pytest.mark.smoke
def test_engine_stack_persists_parallel_router_and_crt_alert_audit():
    instrument = f"MES-CRT-LIVE-{uuid.uuid4().hex[:8]}"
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

    _post_sequence(instrument, sequence)

    routing_rows = _psql(
        "SELECT r.orb_eligible, r.crt_eligible, r.route_phase "
        "FROM routing_outcomes r "
        "JOIN market_bars m ON m.id = r.market_bar_id "
        f"WHERE m.instrument = '{instrument}' "
        "ORDER BY r.id;"
    )
    assert any(row.startswith("t|t|") for row in routing_rows)

    crt_rows = _psql(
        "SELECT s.phase, s.fired "
        "FROM strategy_decisions s "
        "JOIN market_bars m ON m.id = s.market_bar_id "
        f"WHERE m.instrument = '{instrument}' AND s.strategy_name = 'CRT-P8b' "
        "ORDER BY s.id;"
    )
    assert "crt_entry_admitted_waiting_progress|t" in crt_rows
    assert "crt_progress_checkpoint_reached_after_alert|f" in crt_rows

    alert_rows = _psql(
        "SELECT strategy, alert_id, provisional "
        "FROM alert_events "
        f"WHERE instrument = '{instrument}' "
        "ORDER BY id;"
    )
    assert any(row.startswith("CRT-P8b|crt-p8b-") and row.endswith("|t") for row in alert_rows)
