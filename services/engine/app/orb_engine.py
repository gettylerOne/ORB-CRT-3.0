from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

from app.orb_config import OrbConfig
from app.orb_schemas import OrbDecision
from app.schemas import EngineBarPayload
from app.schemas import SessionClassification


_PHASE_MAP = {
    "watching_long_retest": "watch_long_retest",
    "watching_short_retest": "watch_short_retest",
}


def _workspace_root() -> Path:
    current = Path(__file__).resolve()
    for candidate in [current.parent, *current.parents]:
        if (candidate / "gsd_handoff" / "legacy" / "orb_bot.py").exists():
            return candidate
    raise FileNotFoundError("Unable to locate gsd_handoff/legacy/orb_bot.py from orb_engine.py")


def _legacy_orb_path() -> Path:
    return _workspace_root() / "gsd_handoff" / "legacy" / "orb_bot.py"


_LEGACY_MODULE: ModuleType | None = None


def load_legacy_orb_module() -> ModuleType:
    global _LEGACY_MODULE
    if _LEGACY_MODULE is None:
        legacy_path = _legacy_orb_path()
        spec = importlib.util.spec_from_file_location("legacy_orb_bot", legacy_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load legacy ORB module from {legacy_path}")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _LEGACY_MODULE = module
    return _LEGACY_MODULE


def normalize_phase(legacy_phase: str) -> str:
    return _PHASE_MAP.get(legacy_phase, legacy_phase)


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _jsonify(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonify(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [_jsonify(inner) for inner in value]
    return value


def decision_view(decision: OrbDecision) -> dict[str, Any]:
    raw_result = decision.decision_payload["raw_result"]
    raw_decision = raw_result.get("decision", {})
    return {
        "strategy_name": decision.strategy_name,
        "orb_phase": decision.phase,
        "orb_fired": decision.fired,
        "legacy_phase": raw_result.get("phase"),
        "action": raw_decision.get("action"),
        "grade": raw_decision.get("grade"),
        "direction": raw_decision.get("direction"),
        "reasons": raw_decision.get("reasons", []),
        "or_high": _to_decimal(raw_result.get("or_high")),
        "or_low": _to_decimal(raw_result.get("or_low")),
        "or_width": _to_decimal(raw_result.get("or_width")),
    }


def _build_payload(payload: EngineBarPayload) -> dict[str, Any]:
    return {
        "ts": payload.ts.isoformat().replace("+00:00", "Z"),
        "open": float(payload.open),
        "high": float(payload.high),
        "low": float(payload.low),
        "close": float(payload.close),
        "vwap": float(payload.vwap),
        "major_news": payload.major_news,
    }


class OrbEngine:
    def __init__(self, config: OrbConfig | None = None):
        self.config = config or OrbConfig()
        legacy = load_legacy_orb_module()
        self._legacy = legacy.OrbEngine(
            legacy.Config(
                symbol=self.config.instrument,
                timezone=self.config.timezone,
                or_start=self.config.or_start,
                or_end=self.config.or_end,
                trade_end=self.config.trade_end,
                max_alerts_per_day=self.config.max_alerts_per_day,
                or_min_points=float(self.config.or_min_points),
                or_max_points=float(self.config.or_max_points),
                retest_tolerance_points=float(self.config.retest_tolerance_points),
                max_breakout_candle_points=float(self.config.max_breakout_candle_points),
                min_rr=float(self.config.min_rr),
                rr_estimate=float(self.config.rr_estimate),
                retest_max_bars=self.config.retest_max_bars,
                min_actionable_grade=self.config.min_actionable_grade,
                enable_no_trade_alerts=self.config.enable_no_trade_alerts,
                no_trade_alert_interval_bars=self.config.no_trade_alert_interval_bars,
                telegram_bot_token="",
                telegram_chat_id="",
                enable_telegram_charts=self.config.enable_telegram_charts,
                chart_lookback_bars=self.config.chart_lookback_bars,
                enable_csv_logging=self.config.enable_csv_logging,
                log_dir=self.config.log_dir,
                enable_state_persistence=self.config.enable_state_persistence,
                state_file=self.config.state_file,
                max_recent_bar_keys=self.config.max_recent_bar_keys,
            )
        )

    def on_bar(
        self, payload: EngineBarPayload, classification: SessionClassification
    ) -> OrbDecision:
        if not classification.bar_closed:
            raise ValueError("ORB evaluation requires closed bars")

        result = self._legacy.on_bar(_build_payload(payload))
        legacy_phase = str(result["phase"])
        phase = normalize_phase(legacy_phase)
        decision = result.get("decision", {})
        decision_payload = {
            "legacy_phase": legacy_phase,
            "normalized_phase": phase,
            "classification": {
                "session_day": classification.session_day.isoformat(),
                "local_ts": classification.local_ts.isoformat(),
                "in_or_window": classification.in_or_window,
                "eligible_trade_window": classification.eligible_trade_window,
                "bar_closed": classification.bar_closed,
                "session_phase": classification.session_phase,
                "suppression_reason": classification.suppression_reason,
            },
            "decision": _jsonify(decision),
            "raw_result": _jsonify(result),
        }

        return OrbDecision(
            strategy_name="ORB",
            phase=phase,
            fired=bool(result.get("fired", False)),
            decision_payload=decision_payload,
            created_at=classification.local_ts,
        )

_ENGINE_REGISTRY: dict[str, OrbEngine] = {}


def get_orb_engine(instrument: str) -> OrbEngine:
    if instrument not in _ENGINE_REGISTRY:
        _ENGINE_REGISTRY[instrument] = OrbEngine(OrbConfig(instrument=instrument))
    return _ENGINE_REGISTRY[instrument]


def reset_orb_engines() -> None:
    _ENGINE_REGISTRY.clear()
