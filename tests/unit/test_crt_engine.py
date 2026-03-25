from datetime import datetime
from decimal import Decimal
import os
import sys
from zoneinfo import ZoneInfo


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.crt_engine import CrtEngine
from app.crt_engine import load_legacy_crt_module
from app.schemas import EngineBarPayload


CHICAGO = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")


def _utc_ts(hour: int, minute: int) -> datetime:
    return datetime(2026, 3, 24, hour, minute, tzinfo=CHICAGO).astimezone(UTC)


def _bar(raw_bar_id: int, hour: int, minute: int, open_: str, high: str, low: str, close: str) -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=raw_bar_id,
        instrument="MES",
        ts=_utc_ts(hour, minute),
        open=Decimal(open_),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
        vwap=Decimal(close),
        major_news=False,
    )


def _payload_dict(payload: EngineBarPayload) -> dict:
    return {
        "ts": payload.ts.isoformat().replace("+00:00", "Z"),
        "open": float(payload.open),
        "high": float(payload.high),
        "low": float(payload.low),
        "close": float(payload.close),
        "vwap": float(payload.vwap),
        "major_news": payload.major_news,
    }


def _crt_sequence() -> list[EngineBarPayload]:
    return [
        _bar(1, 8, 0, "105", "110", "100", "105"),
        _bar(2, 8, 2, "105", "106", "104", "105"),
        _bar(3, 9, 0, "106", "111", "102", "109"),
        _bar(4, 9, 2, "109", "110", "108", "109"),
        _bar(5, 9, 4, "103", "103", "102.6", "102.8"),
        _bar(6, 9, 6, "102.5", "103", "101", "101"),
        _bar(7, 9, 8, "101", "101.2", "100.4", "100.6"),
        _bar(8, 9, 10, "100.8", "101.3", "100.2", "100.4"),
        _bar(9, 9, 12, "100.4", "100.7", "100.1", "100.3"),
    ]


def test_replay_matches_legacy_transitions():
    sequence = _crt_sequence()
    new_engine = CrtEngine("/MES")
    legacy = load_legacy_crt_module()
    legacy_engine = legacy.CRTLiveDetector(symbol="/MES")

    new_results = [new_engine.on_bar(bar) for bar in sequence]
    legacy_results = [legacy_engine.on_bar(_payload_dict(bar)) for bar in sequence]

    assert [result.phase for result in new_results] == [result.phase for result in legacy_results]
    assert [result.fired for result in new_results] == [result.fired for result in legacy_results]


def test_first_alert_fires_at_entry_admission_only():
    engine = CrtEngine("/MES")
    results = [engine.on_bar(bar) for bar in _crt_sequence()]

    phases = [result.phase for result in results]
    assert "crt_entry_admitted_waiting_progress" in phases
    fired_phases = [result.phase for result in results if result.fired]
    assert fired_phases == ["crt_entry_admitted_waiting_progress"]


def test_later_progress_state_is_audit_only():
    engine = CrtEngine("/MES")
    results = [engine.on_bar(bar) for bar in _crt_sequence()]

    assert results[-1].phase == "crt_progress_checkpoint_reached_after_alert"
    assert results[-1].fired is False


def test_duplicate_alert_path_is_preserved():
    engine = CrtEngine("/MES")
    results = [engine.on_bar(bar) for bar in _crt_sequence()]
    fired = next(result for result in results if result.fired)

    duplicate = engine._legacy._build_alert(  # noqa: SLF001
        "SHORT",
        102.0,
        111.25,
        100.0,
        datetime.fromisoformat(fired.decision_payload["raw_result"]["qualified_ts"]),
        phase="crt_entry_admitted_waiting_progress",
        qualified_by="entry_admitted",
    )

    assert duplicate.phase == "crt_duplicate_alert"
    assert duplicate.fired is False
