import subprocess
import uuid

import httpx
import pytest


def _fetch_session_snapshot(instrument: str) -> tuple[str, str, str]:
    sql = (
        "SELECT s.in_or_window::text, s.eligible_trade_window::text, s.bar_closed::text "
        "FROM session_snapshots s "
        "JOIN market_bars m ON m.id = s.market_bar_id "
        f"WHERE m.instrument = '{instrument}' "
        "ORDER BY s.id DESC LIMIT 1;"
    )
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
            ",",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    row = result.stdout.strip()
    assert row, f"no session snapshot found for instrument {instrument}"
    in_or_window, eligible_trade_window, bar_closed = row.split(",")
    return in_or_window, eligible_trade_window, bar_closed


@pytest.mark.smoke
def test_engine_persists_or_window_session_snapshot():
    instrument = f"MES-{uuid.uuid4().hex[:8]}"
    payload = {
        "instrument": instrument,
        "ts": "2026-03-24T13:32:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }

    with httpx.Client(timeout=10.0) as client:
        response = client.post("http://localhost:8001/bars", json=payload)
        assert response.status_code == 202, response.text

        engine_response = client.get("http://localhost:8002/ingest/last")
        assert engine_response.status_code == 200
        last_bar = engine_response.json()["last_bar"]
        assert last_bar["instrument"] == instrument
        assert last_bar["session_phase"] == "or_window"
        assert last_bar["in_or_window"] is True
        assert last_bar["eligible_trade_window"] is False
        assert last_bar["suppressed"] is False

    assert _fetch_session_snapshot(instrument) == ("true", "false", "true")


@pytest.mark.smoke
def test_engine_marks_off_hours_bar_as_suppressed():
    instrument = f"MES-{uuid.uuid4().hex[:8]}"
    payload = {
        "instrument": instrument,
        "ts": "2026-03-24T15:30:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }

    with httpx.Client(timeout=10.0) as client:
        response = client.post("http://localhost:8001/bars", json=payload)
        assert response.status_code == 202, response.text

        engine_response = client.get("http://localhost:8002/ingest/last")
        assert engine_response.status_code == 200
        last_bar = engine_response.json()["last_bar"]
        assert last_bar["instrument"] == instrument
        assert last_bar["session_phase"] == "outside_trade_window"
        assert last_bar["suppression_reason"] == "outside_trade_window"
        assert last_bar["suppressed"] is True

    assert _fetch_session_snapshot(instrument) == ("false", "false", "true")
