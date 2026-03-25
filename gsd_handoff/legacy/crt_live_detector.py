from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
TRIGGER_CLOSE_BUFFER = 0.5
TRIGGER_CLOSE_LOCATION_MIN = 0.80
POINT_VALUE = 5.0
MES_STOP_BUFFER = 0.25


@dataclass(slots=True)
class CrtDecisionEvent:
    strategy: str
    phase: str
    fired: bool
    alert_id: str | None
    alert_text: str | None
    decision: dict[str, Any]
    raw_result: dict[str, Any]


class CRTLivedetectorStateError(Exception):
    pass


class CRTLiveDetector:
    def __init__(self, symbol: str = "/MES"):
        self.symbol = symbol
        self._current_h1 = None
        self._current_h1_end = None
        self._completed_h1: list[dict[str, Any]] = []
        self._current_m2 = None
        self._current_m2_end = None
        self._pending_setup: dict[str, Any] | None = None
        self._active_trade: dict[str, Any] | None = None
        self._last_alert_id = ""

    def on_bar(self, payload: dict[str, Any]) -> CrtDecisionEvent:
        local_dt = self._to_local_dt(payload)
        bar_1h = self._update_bucket(payload, local_dt, minutes=60, bucket_type="h1")
        if bar_1h is not None:
            self._on_h1_close(bar_1h)

        bar_2m = self._update_bucket(payload, local_dt, minutes=2, bucket_type="m2")
        if bar_2m is None:
            return self._event("awaiting_2m_close", False, None, None, {"reasons": ["building_exec_bar"]}, {})

        event = self._on_m2_close(bar_2m)
        return event

    def _event(self, phase: str, fired: bool, alert_id: str | None, alert_text: str | None, decision: dict[str, Any], raw: dict[str, Any]) -> CrtDecisionEvent:
        return CrtDecisionEvent(
            strategy="CRT-P8b",
            phase=phase,
            fired=fired,
            alert_id=alert_id,
            alert_text=alert_text,
            decision=decision,
            raw_result=raw,
        )

    def _to_local_dt(self, payload: dict[str, Any]) -> datetime:
        raw_ts = str(payload["ts"]).replace("Z", "+00:00")
        dt = datetime.fromisoformat(raw_ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=CT)
        return dt.astimezone(CT)

    def _bucket_end(self, dt: datetime, minutes: int) -> datetime:
        base = dt.replace(second=0, microsecond=0)
        total = base.hour * 60 + base.minute
        if total % minutes == 0:
            bucket_total = total
        else:
            bucket_total = ((total // minutes) + 1) * minutes
        day_offset, bucket_total = divmod(bucket_total, 24 * 60)
        return base.replace(hour=0, minute=0) + timedelta(days=day_offset, minutes=bucket_total)

    def _new_bucket(self, payload: dict[str, Any], bucket_end: datetime) -> dict[str, Any]:
        return {
            "timestamp": bucket_end.astimezone(ZoneInfo("UTC")),
            "ts_ct": bucket_end,
            "open": float(payload["open"]),
            "high": float(payload["high"]),
            "low": float(payload["low"]),
            "close": float(payload["close"]),
        }

    def _update_bucket(self, payload: dict[str, Any], local_dt: datetime, minutes: int, bucket_type: str) -> dict[str, Any] | None:
        bucket_end = self._bucket_end(local_dt, minutes)
        current_name = f"_current_{bucket_type}"
        end_name = f"_current_{bucket_type}_end"
        current = getattr(self, current_name)
        current_end = getattr(self, end_name)

        if current is None:
            setattr(self, current_name, self._new_bucket(payload, bucket_end))
            setattr(self, end_name, bucket_end)
            return None

        if bucket_end == current_end:
            current["high"] = max(current["high"], float(payload["high"]))
            current["low"] = min(current["low"], float(payload["low"]))
            current["close"] = float(payload["close"])
            return None

        finalized = current
        setattr(self, current_name, self._new_bucket(payload, bucket_end))
        setattr(self, end_name, bucket_end)
        return finalized

    def _on_h1_close(self, bar: dict[str, Any]) -> None:
        self._completed_h1.append(bar)
        if len(self._completed_h1) > 4:
            self._completed_h1 = self._completed_h1[-4:]
        if len(self._completed_h1) < 2:
            return
        ref_bar = self._completed_h1[-2]
        setup_bar = self._completed_h1[-1]
        setup = self._classify_setup(ref_bar, setup_bar)
        if not setup["valid"]:
            if self._pending_setup and setup_bar["timestamp"] >= self._pending_setup["expiry_ts"]:
                self._pending_setup = None
                self._active_trade = None
            return
        self._pending_setup = {
            **setup,
            "setup_ts": setup_bar["timestamp"],
            "expiry_ts": setup_bar["timestamp"] + timedelta(hours=1),
            "reference_range": round(float(ref_bar["high"]) - float(ref_bar["low"]), 4),
        }
        self._active_trade = None

    def _classify_setup(self, ref_bar: dict[str, Any], setup_bar: dict[str, Any]) -> dict[str, Any]:
        swept_high = float(setup_bar["high"]) > float(ref_bar["high"])
        swept_low = float(setup_bar["low"]) < float(ref_bar["low"])
        if swept_high and swept_low:
            return {"valid": False, "reason": "DOUBLE_SWEEP_SETUP"}
        if swept_high and float(setup_bar["close"]) < float(ref_bar["high"]):
            return {
                "valid": True,
                "direction": "SHORT",
                "entry_trigger": float(setup_bar["low"]),
                "stop_price": round(float(setup_bar["high"]) + MES_STOP_BUFFER, 4),
                "target_price": round(float(ref_bar["low"]), 4),
            }
        if swept_low and float(setup_bar["close"]) > float(ref_bar["low"]):
            return {
                "valid": True,
                "direction": "LONG",
                "entry_trigger": float(setup_bar["high"]),
                "stop_price": round(float(setup_bar["low"]) - MES_STOP_BUFFER, 4),
                "target_price": round(float(ref_bar["high"]), 4),
            }
        return {"valid": False, "reason": "NO_VALID_SWEEP_REJECTION"}

    def _on_m2_close(self, bar: dict[str, Any]) -> CrtDecisionEvent:
        if not self._pending_setup:
            return self._event("no_pending_setup", False, None, None, {"reasons": ["no_pending_setup"]}, {})

        setup = self._pending_setup
        bar_ts = bar["timestamp"]
        if bar_ts <= setup["setup_ts"]:
            return self._event("waiting_after_setup", False, None, None, {"reasons": ["await_post_setup_exec"]}, {})
        if bar_ts > setup["expiry_ts"]:
            self._pending_setup = None
            self._active_trade = None
            return self._event("setup_expired", False, None, None, {"reasons": ["setup_expired"]}, {})

        direction = setup["direction"]
        entry_price = setup["entry_trigger"]
        stop_price = setup["stop_price"]
        target_price = setup["target_price"]
        close = float(bar["close"])
        high = float(bar["high"])
        low = float(bar["low"])
        open_ = float(bar["open"])

        if self._active_trade is None:
            trigger_ready = False
            if direction == "LONG" and close >= entry_price + TRIGGER_CLOSE_BUFFER:
                trigger_ready = True
            elif direction == "SHORT" and close <= entry_price - TRIGGER_CLOSE_BUFFER:
                trigger_ready = True
            if not trigger_ready:
                return self._event("crt_trigger_not_ready", False, None, None, {"reasons": ["crt_trigger_not_ready"]}, {})

            candle_range = high - low
            if candle_range <= 0:
                return self._event("crt_zero_range_trigger", False, None, None, {"reasons": ["zero_range_trigger"]}, {})
            if direction == "LONG":
                close_location = (close - low) / candle_range
            else:
                close_location = (high - close) / candle_range
            if close_location < TRIGGER_CLOSE_LOCATION_MIN:
                return self._event("crt_close_location_failed", False, None, None, {"reasons": ["close_location_failed"]}, {})

            if direction == "LONG":
                progress_target = entry_price + 0.25 * (target_price - entry_price)
            else:
                progress_target = entry_price - 0.25 * (entry_price - target_price)
            self._active_trade = {
                "entry_ts": bar_ts,
                "entry_price": entry_price,
                "stop_price": stop_price,
                "target_price": target_price,
                "progress_target": progress_target,
                "progress_bars_checked": 0,
                "initial_alert_fired": True,
            }
            return self._build_alert(
                direction,
                entry_price,
                stop_price,
                target_price,
                bar_ts,
                phase="crt_entry_admitted_waiting_progress",
                qualified_by="entry_admitted",
            )

        trade = self._active_trade
        if direction == "LONG":
            stop_hit = low <= stop_price
            target_hit = high >= target_price
        else:
            stop_hit = high >= stop_price
            target_hit = low <= target_price

        if target_hit:
            self._pending_setup = None
            self._active_trade = None
            return self._event(
                "crt_target_reached_after_alert",
                False,
                None,
                None,
                {"direction": direction, "reasons": ["target_reached_after_alert"]},
                {
                    "entry_price": round(trade["entry_price"], 4),
                    "stop_price": round(stop_price, 4),
                    "target_price": round(target_price, 4),
                    "qualified_by": "entry_admitted",
                    "resolved_by": "target_reached",
                    "qualified_ts": trade["entry_ts"].isoformat(),
                    "resolved_ts": bar_ts.isoformat(),
                    "pnl_point_value": POINT_VALUE,
                },
            )
        if stop_hit:
            self._pending_setup = None
            self._active_trade = None
            return self._event("crt_stopped_before_qualification", False, None, None, {"direction": direction, "reasons": ["stopped_before_qualification"]}, {})

        trade["progress_bars_checked"] += 1
        progress_target = trade["progress_target"]
        progress_reached = (direction == "LONG" and high >= progress_target) or (direction == "SHORT" and low <= progress_target)
        if progress_reached:
            return self._event(
                "crt_progress_checkpoint_reached_after_alert",
                False,
                None,
                None,
                {"direction": direction, "reasons": ["progress_checkpoint_reached_after_alert"]},
                {
                    "entry_price": round(trade["entry_price"], 4),
                    "stop_price": round(stop_price, 4),
                    "target_price": round(target_price, 4),
                    "qualified_by": "entry_admitted",
                    "resolved_by": "early_progress_checkpoint",
                    "qualified_ts": trade["entry_ts"].isoformat(),
                    "resolved_ts": bar_ts.isoformat(),
                    "pnl_point_value": POINT_VALUE,
                },
            )
        if trade["progress_bars_checked"] >= 3:
            self._pending_setup = None
            self._active_trade = None
            return self._event("crt_progress_checkpoint_failed", False, None, None, {"direction": direction, "reasons": ["progress_checkpoint_failed"]}, {})
        return self._event("crt_waiting_progress_checkpoint", False, None, None, {"direction": direction, "reasons": ["waiting_progress_checkpoint"]}, {})

    def _build_alert(
        self,
        direction: str,
        entry_price: float,
        stop_price: float,
        target_price: float,
        bar_ts: datetime,
        phase: str,
        qualified_by: str,
    ) -> CrtDecisionEvent:
        alert_id = f"crt-p8b-{direction.lower()}-{bar_ts.strftime('%Y%m%d%H%M')}"
        if alert_id == self._last_alert_id:
            return self._event("crt_duplicate_alert", False, None, None, {"direction": direction, "reasons": ["duplicate_alert"]}, {})
        self._last_alert_id = alert_id
        alert_text = (
            f"CRT-P8b DRY-RUN {direction} {self.symbol} | entry {entry_price:.2f} | stop {stop_price:.2f} | "
            f"target {target_price:.2f} | provisional strategy | qualified_by={qualified_by}"
        )
        raw = {
            "entry_price": round(entry_price, 4),
            "stop_price": round(stop_price, 4),
            "target_price": round(target_price, 4),
            "qualified_by": qualified_by,
            "qualified_ts": bar_ts.isoformat(),
            "pnl_point_value": POINT_VALUE,
        }
        return self._event(
            phase,
            True,
            alert_id,
            alert_text,
            {"direction": direction, "reasons": [qualified_by], "provisional": True},
            raw,
        )
