from __future__ import annotations

from datetime import datetime
from decimal import Decimal
import importlib.util
from pathlib import Path
import sys
from types import ModuleType
from typing import Any

from app.crt_schemas import CrtDecision
from app.schemas import EngineBarPayload


_LEGACY_MODULE: ModuleType | None = None


def _workspace_root() -> Path:
    current = Path(__file__).resolve()
    for candidate in [current.parent, *current.parents]:
        if (candidate / "gsd_handoff" / "legacy" / "crt_live_detector.py").exists():
            return candidate
    raise FileNotFoundError("Unable to locate gsd_handoff/legacy/crt_live_detector.py from crt_engine.py")


def _legacy_crt_path() -> Path:
    return _workspace_root() / "gsd_handoff" / "legacy" / "crt_live_detector.py"


def load_legacy_crt_module() -> ModuleType:
    global _LEGACY_MODULE
    if _LEGACY_MODULE is None:
        legacy_path = _legacy_crt_path()
        spec = importlib.util.spec_from_file_location("legacy_crt_live_detector", legacy_path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Unable to load legacy CRT module from {legacy_path}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        _LEGACY_MODULE = module
    return _LEGACY_MODULE


def _jsonify(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _jsonify(inner) for key, inner in value.items()}
    if isinstance(value, list):
        return [_jsonify(inner) for inner in value]
    return value


def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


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


class CrtEngine:
    def __init__(self, symbol: str = "/MES"):
        legacy = load_legacy_crt_module()
        self._legacy = legacy.CRTLiveDetector(symbol=symbol)

    def on_bar(self, payload: EngineBarPayload) -> CrtDecision:
        event = self._legacy.on_bar(_build_payload(payload))
        decision_payload = {
            "decision": _jsonify(event.decision),
            "raw_result": _jsonify(event.raw_result),
        }
        return CrtDecision(
            strategy_name=event.strategy,
            phase=event.phase,
            fired=event.fired,
            decision_payload=decision_payload,
            created_at=payload.ts,
            alert_id=event.alert_id,
            alert_text=event.alert_text,
        )


def blocked_crt_decision(payload: EngineBarPayload, reason: str) -> CrtDecision:
    return CrtDecision(
        strategy_name="CRT-P8b",
        phase="crt_not_eligible",
        fired=False,
        decision_payload={
            "decision": {"reasons": [reason]},
            "raw_result": {},
        },
        created_at=payload.ts,
        alert_id=None,
        alert_text=None,
    )


def decision_view(decision: CrtDecision) -> dict[str, Any]:
    raw_result = decision.decision_payload.get("raw_result", {})
    raw_decision = decision.decision_payload.get("decision", {})
    return {
        "crt_strategy_name": decision.strategy_name,
        "crt_phase": decision.phase,
        "crt_fired": decision.fired,
        "crt_alert_id": decision.alert_id,
        "crt_direction": raw_decision.get("direction"),
        "crt_reasons": raw_decision.get("reasons", []),
        "crt_provisional": raw_decision.get("provisional", True),
        "crt_entry_price": _to_decimal(raw_result.get("entry_price")),
        "crt_stop_price": _to_decimal(raw_result.get("stop_price")),
        "crt_target_price": _to_decimal(raw_result.get("target_price")),
    }


_ENGINE_REGISTRY: dict[str, CrtEngine] = {}


def get_crt_engine(instrument: str) -> CrtEngine:
    if instrument not in _ENGINE_REGISTRY:
        symbol = instrument if instrument.startswith("/") else f"/{instrument}"
        _ENGINE_REGISTRY[instrument] = CrtEngine(symbol=symbol)
    return _ENGINE_REGISTRY[instrument]


def reset_crt_engines() -> None:
    _ENGINE_REGISTRY.clear()
