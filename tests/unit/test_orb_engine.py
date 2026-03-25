from datetime import datetime
from decimal import Decimal
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

import pytest


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.orb_engine import OrbEngine
from app.orb_engine import load_legacy_orb_module
from app.schemas import EngineBarPayload
from app.schemas import SessionClassification


UTC = ZoneInfo("UTC")
CHICAGO = ZoneInfo("America/Chicago")


def _utc_ts(year: int, month: int, day: int, hour: int, minute: int) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=CHICAGO).astimezone(UTC)


def _bar(raw_bar_id: int, ts: datetime, open_: str, high: str, low: str, close: str, vwap: str) -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=raw_bar_id,
        instrument="MES",
        ts=ts,
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        vwap=Decimal(vwap),
        major_news=False,
    )


def _classification(ts: datetime, phase: str, *, in_or_window: bool, eligible: bool, bar_closed: bool = True) -> SessionClassification:
    local_ts = ts.astimezone(CHICAGO)
    return SessionClassification(
        session_day=local_ts.date(),
        local_ts=local_ts,
        in_or_window=in_or_window,
        eligible_trade_window=eligible,
        bar_closed=bar_closed,
        session_phase=phase,
        suppression_reason=None if eligible or in_or_window else "outside_trade_window",
    )


def _run_sequence(sequence: list[tuple[EngineBarPayload, SessionClassification]]) -> list:
    engine = OrbEngine()
    decisions = []
    for payload, classification in sequence:
        decisions.append(engine.on_bar(payload, classification))
    return decisions


def _legacy_sequence(sequence: list[EngineBarPayload]) -> list[dict]:
    legacy = load_legacy_orb_module()
    engine = legacy.OrbEngine(
        legacy.Config(
            symbol="MES",
            telegram_bot_token="",
            telegram_chat_id="",
            enable_csv_logging=False,
            enable_state_persistence=False,
            enable_telegram_charts=False,
        )
    )
    results = []
    for payload in sequence:
        results.append(
            engine.on_bar(
                {
                    "ts": payload.ts.isoformat().replace("+00:00", "Z"),
                    "open": float(payload.open),
                    "high": float(payload.high),
                    "low": float(payload.low),
                    "close": float(payload.close),
                    "vwap": float(payload.vwap),
                    "major_news": payload.major_news,
                }
            )
        )
    return results


def _valid_or_sequence() -> list[tuple[EngineBarPayload, SessionClassification]]:
    bars = [
        _bar(1, _utc_ts(2026, 3, 24, 8, 30), "101", "103", "100", "101", "101"),
        _bar(2, _utc_ts(2026, 3, 24, 8, 44), "103", "106", "100", "105", "104"),
    ]
    classifications = [
        _classification(bars[0].ts, "or_window", in_or_window=True, eligible=False),
        _classification(bars[1].ts, "or_window", in_or_window=True, eligible=False),
    ]
    return list(zip(bars, classifications))


def test_building_or_accumulates_range():
    sequence = _valid_or_sequence()
    decisions = _run_sequence(sequence)

    assert decisions[0].phase == "building_or"
    assert decisions[1].phase == "building_or"
    assert decisions[1].decision_payload["raw_result"]["or_high"] == 106.0
    assert decisions[1].decision_payload["raw_result"]["or_low"] == 100.0


def test_or_width_invalid_day():
    bars = [
        _bar(1, _utc_ts(2026, 3, 24, 8, 30), "101", "110", "100", "101", "101"),
        _bar(2, _utc_ts(2026, 3, 24, 8, 44), "103", "113", "99", "112", "110"),
        _bar(3, _utc_ts(2026, 3, 24, 8, 50), "112", "113", "111", "112", "112"),
    ]
    classifications = [
        _classification(bars[0].ts, "or_window", in_or_window=True, eligible=False),
        _classification(bars[1].ts, "or_window", in_or_window=True, eligible=False),
        _classification(bars[2].ts, "eligible_trade_window", in_or_window=False, eligible=True),
    ]

    decisions = _run_sequence(list(zip(bars, classifications)))

    assert decisions[-1].phase == "or_width_invalid"
    assert decisions[-1].fired is False


def test_replay_matches_legacy_transitions():
    sequence = _valid_or_sequence() + [
        (
            _bar(3, _utc_ts(2026, 3, 24, 8, 50), "105", "107", "106", "107", "106.5"),
            _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
        ),
        (
            _bar(4, _utc_ts(2026, 3, 24, 8, 51), "107", "109", "106", "108", "107.5"),
            _classification(_utc_ts(2026, 3, 24, 8, 51), "eligible_trade_window", in_or_window=False, eligible=True),
        ),
    ]

    new_results = _run_sequence(sequence)
    legacy_results = _legacy_sequence([payload for payload, _ in sequence])

    for new_result, legacy_result in zip(new_results, legacy_results):
        assert new_result.decision_payload["legacy_phase"] == legacy_result["phase"]
        assert new_result.fired == bool(legacy_result.get("fired", False))


@pytest.mark.parametrize(
    ("expected_phase", "sequence"),
    [
        (
            "outside_trade_window",
            [(
                _bar(10, _utc_ts(2026, 3, 24, 8, 20), "100", "101", "99", "100", "100"),
                _classification(_utc_ts(2026, 3, 24, 8, 20), "outside_trade_window", in_or_window=False, eligible=False),
            )],
        ),
        (
            "building_or",
            _valid_or_sequence()[:1],
        ),
        (
            "or_not_ready",
            [(
                _bar(11, _utc_ts(2026, 3, 24, 8, 50), "100", "101", "99", "100", "100"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )],
        ),
        (
            "watch_long_retest",
            _valid_or_sequence() + [(
                _bar(12, _utc_ts(2026, 3, 24, 8, 50), "105", "107", "106", "107", "106.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )],
        ),
        (
            "watch_short_retest",
            _valid_or_sequence() + [(
                _bar(13, _utc_ts(2026, 3, 24, 8, 50), "101", "100", "99", "99", "99.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )],
        ),
        (
            "no_breakout",
            _valid_or_sequence() + [(
                _bar(14, _utc_ts(2026, 3, 24, 8, 50), "103", "104", "101", "103", "103"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )],
        ),
        (
            "retest_timeout",
            _valid_or_sequence()
            + [(
                _bar(15, _utc_ts(2026, 3, 24, 8, 50), "105", "107", "106", "107", "106.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )]
            + [
                (
                    _bar(16 + idx, _utc_ts(2026, 3, 24, 8, 51 + idx), "108", "109", "108", "108.5", "108"),
                    _classification(_utc_ts(2026, 3, 24, 8, 51 + idx), "eligible_trade_window", in_or_window=False, eligible=True),
                )
                for idx in range(4)
            ],
        ),
        (
            "long_conditions_met_but_not_fired",
            _valid_or_sequence()
            + [(
                _bar(20, _utc_ts(2026, 3, 24, 8, 50), "105", "107", "106", "107", "106.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )]
            + [(
                _bar(21, _utc_ts(2026, 3, 24, 8, 51), "107", "109", "106", "108", "107.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 51), "eligible_trade_window", in_or_window=False, eligible=True),
            )],
        ),
        (
            "short_conditions_met_but_not_fired",
            _valid_or_sequence()
            + [(
                _bar(22, _utc_ts(2026, 3, 24, 8, 50), "101", "100", "99", "99", "99.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 50), "eligible_trade_window", in_or_window=False, eligible=True),
            )]
            + [(
                _bar(23, _utc_ts(2026, 3, 24, 8, 51), "99", "100", "97", "98", "98.5"),
                _classification(_utc_ts(2026, 3, 24, 8, 51), "eligible_trade_window", in_or_window=False, eligible=True),
            )],
        ),
    ],
)
def test_all_roadmap_orb_phases_are_observable(expected_phase, sequence):
    decisions = _run_sequence(sequence)
    assert decisions[-1].phase == expected_phase


def test_closed_bars_only_are_evaluated():
    payload = _bar(99, _utc_ts(2026, 3, 24, 8, 50), "100", "101", "99", "100", "100")
    classification = _classification(
        payload.ts,
        "eligible_trade_window",
        in_or_window=False,
        eligible=True,
        bar_closed=False,
    )

    with pytest.raises(ValueError, match="closed bars"):
        OrbEngine().on_bar(payload, classification)
