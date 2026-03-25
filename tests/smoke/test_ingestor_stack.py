import subprocess
import uuid

import httpx
import pytest


def _count_market_bars(instrument: str) -> int:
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
            "-c",
            f"SELECT count(*) FROM market_bars WHERE instrument = '{instrument}';",
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return int(result.stdout.strip())


@pytest.mark.smoke
def test_ingestor_persists_and_forwards_bar():
    instrument = f"MES-{uuid.uuid4().hex[:8]}"
    payload = {
        "instrument": instrument,
        "ts": "2026-03-24T14:45:00Z",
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
        body = response.json()
        assert body["status"] == "accepted"
        assert body["forwarded"] is True

        engine_response = client.get("http://localhost:8002/ingest/last")
        assert engine_response.status_code == 200
        last_bar = engine_response.json()["last_bar"]
        assert last_bar["raw_bar_id"] == body["raw_bar_id"]
        assert last_bar["instrument"] == instrument

    assert _count_market_bars(instrument) == 1


@pytest.mark.smoke
def test_ingestor_rejects_duplicate_bar():
    instrument = f"MES-{uuid.uuid4().hex[:8]}"
    payload = {
        "instrument": instrument,
        "ts": "2026-03-24T15:45:00Z",
        "open": "6000.25",
        "high": "6001.50",
        "low": "5999.75",
        "close": "6001.00",
        "vwap": "6000.80",
        "major_news": False,
    }

    with httpx.Client(timeout=10.0) as client:
        first = client.post("http://localhost:8001/bars", json=payload)
        second = client.post("http://localhost:8001/bars", json=payload)

    assert first.status_code == 202, first.text
    assert second.status_code == 409, second.text
    assert second.json()["status"] == "duplicate"
    assert _count_market_bars(instrument) == 1
