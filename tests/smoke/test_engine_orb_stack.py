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


def _fetch_phases(instrument: str) -> list[str]:
    sql = (
        "SELECT s.phase "
        "FROM strategy_decisions s "
        "JOIN market_bars m ON m.id = s.market_bar_id "
        f"WHERE m.instrument = '{instrument}' AND s.strategy_name = 'ORB' "
        "ORDER BY s.id;"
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
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _post_sequence(instrument: str, sequence: list[dict]) -> list[dict]:
    with httpx.Client(timeout=10.0) as client:
        responses = []
        for payload in sequence:
            response = client.post(
                "http://localhost:8001/bars",
                json={"instrument": instrument, **payload},
            )
            assert response.status_code == 202, response.text
            responses.append(response.json())
        return responses


def _valid_or_sequence() -> list[dict]:
    return [
        {
            "ts": _utc_iso(2026, 3, 24, 8, 30),
            "open": "101",
            "high": "103",
            "low": "100",
            "close": "101",
            "vwap": "101",
            "major_news": False,
        },
        {
            "ts": _utc_iso(2026, 3, 24, 8, 44),
            "open": "103",
            "high": "106",
            "low": "100",
            "close": "105",
            "vwap": "104",
            "major_news": False,
        },
    ]


@pytest.mark.smoke
def test_engine_replay_persists_all_orb_phases():
    phase_sequences = {
        "outside_trade_window": [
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
        "building_or": _valid_or_sequence()[:1],
        "or_not_ready": [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "100",
                "high": "101",
                "low": "99",
                "close": "100",
                "vwap": "100",
                "major_news": False,
            }
        ],
        "or_width_invalid": [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 30),
                "open": "101",
                "high": "110",
                "low": "100",
                "close": "101",
                "vwap": "101",
                "major_news": False,
            },
            {
                "ts": _utc_iso(2026, 3, 24, 8, 44),
                "open": "103",
                "high": "113",
                "low": "99",
                "close": "112",
                "vwap": "110",
                "major_news": False,
            },
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "112",
                "high": "113",
                "low": "111",
                "close": "112",
                "vwap": "112",
                "major_news": False,
            },
        ],
        "watch_long_retest": _valid_or_sequence()
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "105",
                "high": "107",
                "low": "106",
                "close": "107",
                "vwap": "106.5",
                "major_news": False,
            }
        ],
        "watch_short_retest": _valid_or_sequence()
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "101",
                "high": "100",
                "low": "99",
                "close": "99",
                "vwap": "99.5",
                "major_news": False,
            }
        ],
        "no_breakout": _valid_or_sequence()
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "103",
                "high": "104",
                "low": "101",
                "close": "103",
                "vwap": "103",
                "major_news": False,
            }
        ],
        "retest_timeout": _valid_or_sequence()
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "105",
                "high": "107",
                "low": "106",
                "close": "107",
                "vwap": "106.5",
                "major_news": False,
            }
        ]
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 51 + idx),
                "open": "108",
                "high": "109",
                "low": "108",
                "close": "108.5",
                "vwap": "108",
                "major_news": False,
            }
            for idx in range(4)
        ],
        "long_conditions_met_but_not_fired": _valid_or_sequence()
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "105",
                "high": "107",
                "low": "106",
                "close": "107",
                "vwap": "106.5",
                "major_news": False,
            },
            {
                "ts": _utc_iso(2026, 3, 24, 8, 51),
                "open": "107",
                "high": "109",
                "low": "106",
                "close": "108",
                "vwap": "107.5",
                "major_news": False,
            },
        ],
        "short_conditions_met_but_not_fired": _valid_or_sequence()
        + [
            {
                "ts": _utc_iso(2026, 3, 24, 8, 50),
                "open": "101",
                "high": "100",
                "low": "99",
                "close": "99",
                "vwap": "99.5",
                "major_news": False,
            },
            {
                "ts": _utc_iso(2026, 3, 24, 8, 51),
                "open": "99",
                "high": "100",
                "low": "97",
                "close": "98",
                "vwap": "98.5",
                "major_news": False,
            },
        ],
    }

    observed_phases = set()

    for expected_phase, sequence in phase_sequences.items():
        instrument = f"MES-ORB-{uuid.uuid4().hex[:8]}"
        _post_sequence(instrument, sequence)
        phases = _fetch_phases(instrument)
        assert phases, f"no ORB strategy decisions persisted for {instrument}"
        observed_phases.update(phases)
        assert expected_phase in phases

    assert observed_phases == set(phase_sequences.keys())
