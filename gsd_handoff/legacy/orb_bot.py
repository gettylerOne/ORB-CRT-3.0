#!/usr/bin/env python3
import csv
import json
import os
import threading
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from zoneinfo import ZoneInfo
from urllib import error as urlerror
from urllib import parse, request


def env_str(name: str, default: str) -> str:
    return os.getenv(name, default).strip()


def env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)).strip())
    except (TypeError, ValueError):
        return default


def env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)).strip())
    except (TypeError, ValueError):
        return default


def env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return parse_bool(raw)


def parse_hhmm(value: str) -> time:
    h, m = value.split(":")
    return time(hour=int(h), minute=int(m))


def parse_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


GRADE_RANK = {"A-": 1, "A": 2, "A+": 3}


def grade_rank(grade: str) -> int:
    return GRADE_RANK.get(str(grade).strip().upper(), 0)


@dataclass
class Config:
    symbol: str = field(default_factory=lambda: env_str("SYMBOL", "/MES"))
    timezone: str = field(default_factory=lambda: env_str("TIMEZONE", "America/Chicago"))
    or_start: time = field(default_factory=lambda: parse_hhmm(env_str("OR_START", "08:30")))
    or_end: time = field(default_factory=lambda: parse_hhmm(env_str("OR_END", "08:45")))
    trade_end: time = field(default_factory=lambda: parse_hhmm(env_str("TRADE_END", "10:30")))
    max_alerts_per_day: int = field(default_factory=lambda: env_int("MAX_ALERTS_PER_DAY", 3))
    or_min_points: float = field(default_factory=lambda: env_float("OR_MIN_POINTS", 4.0))
    or_max_points: float = field(default_factory=lambda: env_float("OR_MAX_POINTS", 12.0))
    retest_tolerance_points: float = field(default_factory=lambda: env_float("RETEST_TOLERANCE_POINTS", 1.0))
    max_breakout_candle_points: float = field(default_factory=lambda: env_float("MAX_BREAKOUT_CANDLE_POINTS", 6.0))
    min_rr: float = field(default_factory=lambda: env_float("MIN_RR", 1.5))
    rr_estimate: float = field(default_factory=lambda: env_float("RR_ESTIMATE", 1.8))
    retest_max_bars: int = field(default_factory=lambda: env_int("RETEST_MAX_BARS", 3))
    min_actionable_grade: str = field(default_factory=lambda: env_str("MIN_ACTIONABLE_GRADE", "A"))
    enable_no_trade_alerts: bool = field(default_factory=lambda: env_bool("ENABLE_NO_TRADE_ALERTS", False))
    no_trade_alert_interval_bars: int = field(default_factory=lambda: env_int("NO_TRADE_ALERT_INTERVAL_BARS", 6))
    telegram_bot_token: str = field(default_factory=lambda: env_str("TELEGRAM_BOT_TOKEN", ""))
    telegram_chat_id: str = field(default_factory=lambda: env_str("TELEGRAM_CHAT_ID", ""))
    enable_telegram_charts: bool = field(default_factory=lambda: env_bool("ENABLE_TELEGRAM_CHARTS", True))
    chart_lookback_bars: int = field(default_factory=lambda: env_int("CHART_LOOKBACK_BARS", 40))
    enable_csv_logging: bool = field(default_factory=lambda: env_bool("ENABLE_CSV_LOGGING", True))
    log_dir: str = field(default_factory=lambda: env_str("LOG_DIR", "logs"))
    enable_state_persistence: bool = field(default_factory=lambda: env_bool("ENABLE_STATE_PERSISTENCE", True))
    state_file: str = field(default_factory=lambda: env_str("STATE_FILE", "logs/runtime_state.json"))
    max_recent_bar_keys: int = field(default_factory=lambda: env_int("MAX_RECENT_BAR_KEYS", 1000))
    bridge_health_url: str = field(default_factory=lambda: env_str("BRIDGE_HEALTH_URL", "http://127.0.0.1:9000/health"))
    public_bridge_health_url: str = field(default_factory=lambda: env_str("PUBLIC_BRIDGE_HEALTH_URL", ""))
    bind_host: str = field(default_factory=lambda: env_str("BIND_HOST", "0.0.0.0"))
    bind_port: int = field(default_factory=lambda: env_int("BIND_PORT", 8000))


@dataclass
class BreakoutWatch:
    direction: str
    level: float
    started_bar_index: int


@dataclass
class Decision:
    action: str
    grade: str | None
    reasons: list[str]
    direction: str | None = None


@dataclass
class DayState:
    day: str = ""
    bar_index: int = 0
    or_high: float | None = None
    or_low: float | None = None
    alerts_sent: int = 0
    last_alert_id: str = ""
    watch: BreakoutWatch | None = None
    fired_directions: set = field(default_factory=set)
    fired_grade_by_direction: dict = field(default_factory=dict)
    last_no_trade_alert_bar_index: int = 0
    last_bar_local_ts: str = ""
    last_bar_payload: dict = field(default_factory=dict)
    last_bar_result: dict = field(default_factory=dict)
    bars: deque = field(default_factory=deque)


class OrbEngine:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.tz = ZoneInfo(cfg.timezone)
        self.state = DayState()
        self.lock = threading.Lock()
        self.log_lock = threading.Lock()
        self.started_at = datetime.now(self.tz)
        self.metrics = {
            "bars_received": 0,
            "bars_processed": 0,
            "duplicate_bars_ignored": 0,
            "bar_errors": 0,
            "alerts_fired": 0,
            "no_trade_alerts_fired": 0,
            "state_saves": 0,
            "state_loads": 0,
            "state_save_errors": 0,
            "state_load_errors": 0,
        }
        self.recent_bar_keys = deque(maxlen=max(100, self.cfg.max_recent_bar_keys))
        self.recent_bar_key_set = set()
        if self.cfg.enable_csv_logging:
            os.makedirs(self.cfg.log_dir, exist_ok=True)
        self._load_runtime_state()

    def _state_as_dict(self) -> dict:
        watch = None
        if self.state.watch is not None:
            watch = {
                "direction": self.state.watch.direction,
                "level": self.state.watch.level,
                "started_bar_index": self.state.watch.started_bar_index,
            }
        return {
            "day": self.state.day,
            "bar_index": self.state.bar_index,
            "or_high": self.state.or_high,
            "or_low": self.state.or_low,
            "alerts_sent": self.state.alerts_sent,
            "last_alert_id": self.state.last_alert_id,
            "watch": watch,
            "fired_directions": sorted(self.state.fired_directions),
            "fired_grade_by_direction": self.state.fired_grade_by_direction,
            "last_no_trade_alert_bar_index": self.state.last_no_trade_alert_bar_index,
            "last_bar_local_ts": self.state.last_bar_local_ts,
            "last_bar_payload": self.state.last_bar_payload,
            "last_bar_result": self.state.last_bar_result,
            "bars": list(self.state.bars),
            "recent_bar_keys": list(self.recent_bar_keys),
        }

    def _save_runtime_state(self):
        if not self.cfg.enable_state_persistence:
            return
        try:
            parent = os.path.dirname(self.cfg.state_file)
            if parent:
                os.makedirs(parent, exist_ok=True)
            payload = {
                "saved_at": datetime.now(self.tz).isoformat(),
                "symbol": self.cfg.symbol,
                "state": self._state_as_dict(),
            }
            with open(self.cfg.state_file, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            self.metrics["state_saves"] += 1
        except Exception:
            self.metrics["state_save_errors"] += 1

    def _load_runtime_state(self):
        if not self.cfg.enable_state_persistence:
            return
        if not os.path.exists(self.cfg.state_file):
            return
        try:
            with open(self.cfg.state_file, "r", encoding="utf-8") as f:
                payload = json.load(f)
            state = payload.get("state", {})
            self.state.day = str(state.get("day", ""))
            self.state.bar_index = int(state.get("bar_index", 0))
            self.state.or_high = state.get("or_high")
            self.state.or_low = state.get("or_low")
            self.state.alerts_sent = int(state.get("alerts_sent", 0))
            self.state.last_alert_id = str(state.get("last_alert_id", ""))
            watch = state.get("watch")
            if isinstance(watch, dict) and watch.get("direction") in {"LONG", "SHORT"}:
                self.state.watch = BreakoutWatch(
                    direction=str(watch.get("direction")),
                    level=float(watch.get("level")),
                    started_bar_index=int(watch.get("started_bar_index", 0)),
                )
            self.state.fired_directions = set(state.get("fired_directions", []))
            self.state.fired_grade_by_direction = dict(state.get("fired_grade_by_direction", {}))
            self.state.last_no_trade_alert_bar_index = int(state.get("last_no_trade_alert_bar_index", 0))
            self.state.last_bar_local_ts = str(state.get("last_bar_local_ts", ""))
            self.state.last_bar_payload = dict(state.get("last_bar_payload", {}))
            self.state.last_bar_result = dict(state.get("last_bar_result", {}))
            self.state.bars = deque(state.get("bars", []), maxlen=max(10, self.cfg.chart_lookback_bars))
            loaded_keys = list(state.get("recent_bar_keys", []))
            self.recent_bar_keys = deque(loaded_keys[-self.recent_bar_keys.maxlen :], maxlen=self.recent_bar_keys.maxlen)
            self.recent_bar_key_set = set(self.recent_bar_keys)
            self.metrics["state_loads"] += 1
        except Exception:
            self.metrics["state_load_errors"] += 1

    def _append_csv_row(self, path: str, fieldnames: list[str], row: dict):
        with self.log_lock:
            file_exists = os.path.exists(path)
            with open(path, "a", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                if not file_exists:
                    writer.writeheader()
                writer.writerow(row)

    def _log_bar(self, local_dt: datetime, open_: float, high: float, low: float, close: float, vwap: float, major_news: bool):
        if not self.cfg.enable_csv_logging:
            return
        day_key = local_dt.date().isoformat()
        path = os.path.join(self.cfg.log_dir, f"bars_{day_key}.csv")
        self._append_csv_row(
            path,
            ["ts_utc", "ts_local", "symbol", "open", "high", "low", "close", "vwap", "major_news"],
            {
                "ts_utc": local_dt.astimezone(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z"),
                "ts_local": local_dt.isoformat(),
                "symbol": self.cfg.symbol,
                "open": open_,
                "high": high,
                "low": low,
                "close": close,
                "vwap": vwap,
                "major_news": str(bool(major_news)).lower(),
            },
        )

    def _log_alert(self, local_dt: datetime, direction: str, close: float, vwap: float, alert_id: str, alert_text: str):
        if not self.cfg.enable_csv_logging:
            return
        day_key = local_dt.date().isoformat()
        path = os.path.join(self.cfg.log_dir, f"alerts_{day_key}.csv")
        self._append_csv_row(
            path,
            [
                "ts_utc",
                "ts_local",
                "symbol",
                "direction",
                "close",
                "vwap",
                "or_high",
                "or_low",
                "or_width",
                "alert_id",
                "alert_text",
            ],
            {
                "ts_utc": local_dt.astimezone(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z"),
                "ts_local": local_dt.isoformat(),
                "symbol": self.cfg.symbol,
                "direction": direction,
                "close": close,
                "vwap": vwap,
                "or_high": self.state.or_high,
                "or_low": self.state.or_low,
                "or_width": self._or_width(),
                "alert_id": alert_id,
                "alert_text": alert_text,
            },
        )

    def _reset_day(self, day_key: str):
        self.state = DayState(day=day_key)
        self._save_runtime_state()

    def _to_local_dt(self, payload: dict) -> datetime:
        ts = payload.get("ts")
        if not ts:
            raise ValueError("Missing ts field (ISO datetime).")
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=self.tz)
        return dt.astimezone(self.tz)

    @staticmethod
    def _candle_size(bar: dict) -> float:
        return float(bar["high"]) - float(bar["low"])

    @staticmethod
    def _bar_key(local_dt: datetime, payload: dict) -> str:
        return (
            f"{local_dt.isoformat()}|{float(payload['open']):.6f}|{float(payload['high']):.6f}|"
            f"{float(payload['low']):.6f}|{float(payload['close']):.6f}|{float(payload['vwap']):.6f}"
        )

    def _is_duplicate_bar(self, bar_key: str) -> bool:
        with self.lock:
            if bar_key in self.recent_bar_key_set:
                self.metrics["duplicate_bars_ignored"] += 1
                return True
            if len(self.recent_bar_keys) == self.recent_bar_keys.maxlen:
                oldest = self.recent_bar_keys.popleft()
                self.recent_bar_key_set.discard(oldest)
            self.recent_bar_keys.append(bar_key)
            self.recent_bar_key_set.add(bar_key)
            return False

    def ingest_bar(self, payload: dict) -> tuple[dict, datetime]:
        self.metrics["bars_received"] += 1
        local_dt = self._to_local_dt(payload)
        bar_key = self._bar_key(local_dt, payload)
        if self._is_duplicate_bar(bar_key):
            result = {
                "ok": True,
                "phase": "duplicate_bar_ignored",
                "decision": {"action": "NO TRADE", "grade": None, "direction": None, "reasons": ["duplicate_bar"]},
            }
            self.set_last_bar(local_dt, payload, result)
            return result, local_dt
        result = self.on_bar(payload)
        self.set_last_bar(local_dt, payload, result)
        self.metrics["bars_processed"] += 1
        return result, local_dt

    def _http_get_json(self, url: str, timeout: int = 5) -> dict:
        req = request.Request(url, method="GET")
        with request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
        return json.loads(body)

    def _eligible_time(self, t: time) -> bool:
        return self.cfg.or_end <= t <= self.cfg.trade_end

    def _or_ready(self) -> bool:
        return self.state.or_high is not None and self.state.or_low is not None

    def _or_width(self) -> float | None:
        if not self._or_ready():
            return None
        return float(self.state.or_high - self.state.or_low)

    def _or_width_valid(self) -> bool:
        width = self._or_width()
        if width is None:
            return False
        return self.cfg.or_min_points <= width <= self.cfg.or_max_points

    def _send_telegram(self, text: str):
        if not self.cfg.telegram_bot_token or not self.cfg.telegram_chat_id:
            raise RuntimeError("Telegram token/chat_id missing in config.")
        return self._telegram_api("sendMessage", {"chat_id": self.cfg.telegram_chat_id, "text": text})

    def _telegram_api(self, method: str, params: dict):
        url = f"https://api.telegram.org/bot{self.cfg.telegram_bot_token}/{method}"
        data = parse.urlencode(params).encode("utf-8")
        req = request.Request(url, data=data, method="POST")
        try:
            with request.urlopen(req, timeout=15) as resp:
                body = resp.read().decode("utf-8")
            payload = json.loads(body)
            if not payload.get("ok"):
                raise RuntimeError(f"Telegram {method} failed: {payload}")
            return payload
        except urlerror.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            raise RuntimeError(f"Telegram {method} HTTP {exc.code}: {body or exc.reason}") from exc
        except urlerror.URLError as exc:
            raise RuntimeError(f"Telegram {method} URL error: {repr(exc.reason)}") from exc
        except Exception as exc:
            raise RuntimeError(f"Telegram {method} error: {repr(exc)}") from exc

    def _build_chart_url(self, direction: str) -> str | None:
        bars = list(self.state.bars)
        if len(bars) < 5:
            return None
        labels = [bar["label"] for bar in bars]
        close_values = [bar["close"] for bar in bars]
        vwap_values = [bar["vwap"] for bar in bars]
        or_high = self.state.or_high if self.state.or_high is not None else close_values[-1]
        or_low = self.state.or_low if self.state.or_low is not None else close_values[-1]
        chart_cfg = {
            "type": "line",
            "data": {
                "labels": labels,
                "datasets": [
                    {"label": "Close", "data": close_values, "borderColor": "#2a9d8f", "fill": False, "pointRadius": 0, "borderWidth": 2},
                    {"label": "VWAP", "data": vwap_values, "borderColor": "#264653", "fill": False, "pointRadius": 0, "borderWidth": 2},
                    {"label": "OR High", "data": [or_high] * len(labels), "borderColor": "#e76f51", "fill": False, "pointRadius": 0, "borderDash": [5, 3], "borderWidth": 1},
                    {"label": "OR Low", "data": [or_low] * len(labels), "borderColor": "#f4a261", "fill": False, "pointRadius": 0, "borderDash": [5, 3], "borderWidth": 1},
                ],
            },
            "options": {
                "plugins": {"title": {"display": True, "text": f"{self.cfg.symbol} ORB {direction}"}},
                "legend": {"display": True},
                "scales": {
                    "x": {"ticks": {"maxTicksLimit": 8}},
                    "y": {"ticks": {"maxTicksLimit": 8}},
                },
            },
        }
        encoded_cfg = parse.quote(json.dumps(chart_cfg, separators=(",", ":")))
        return f"https://quickchart.io/chart?width=900&height=500&c={encoded_cfg}"

    def _send_alert_chart(self, local_dt: datetime, direction: str):
        if not self.cfg.enable_telegram_charts:
            return
        chart_url = self._build_chart_url(direction)
        if not chart_url:
            return
        caption = (
            f"{self.cfg.symbol} {direction} chart {local_dt.strftime('%Y-%m-%d %H:%M')} CT "
            f"| OR {self.state.or_low:.2f}-{self.state.or_high:.2f}"
        )
        self._telegram_api(
            "sendPhoto",
            {
                "chat_id": self.cfg.telegram_chat_id,
                "photo": chart_url,
                "caption": caption,
            },
        )

    def send_test_grade_alert(self, grade: str, action: str, include_chart: bool = False) -> dict:
        normalized_grade = str(grade).strip().upper()
        normalized_action = str(action).strip().upper()
        if normalized_grade not in GRADE_RANK:
            raise ValueError(f"Invalid grade '{grade}'. Use one of: A+, A, A-")
        if normalized_action not in {"LONG", "SHORT", "NO TRADE"}:
            raise ValueError(f"Invalid action '{action}'. Use one of: LONG, SHORT, NO TRADE")
        if not self.cfg.telegram_bot_token or not self.cfg.telegram_chat_id:
            raise RuntimeError("Telegram token/chat_id missing in config.")

        local_dt = datetime.now(self.tz)
        with self.lock:
            last_payload = dict(self.state.last_bar_payload)
            close = float(last_payload.get("close", 100.0))
            vwap = float(last_payload.get("vwap", close))
            or_low = self.state.or_low if self.state.or_low is not None else round(close - 1.0, 2)
            or_high = self.state.or_high if self.state.or_high is not None else round(close + 1.0, 2)

        reason_text = "manual_test"
        text = (
            f"{normalized_grade} {normalized_action} {self.cfg.symbol} {local_dt.strftime('%H:%M')} CT | "
            f"OR {or_low:.2f}-{or_high:.2f} ({(or_high - or_low):.2f}) | "
            f"close~{close:.2f} vwap~{vwap:.2f} | {reason_text}"
        )
        if normalized_action in {"LONG", "SHORT"}:
            stop = or_low if normalized_action == "LONG" else or_high
            text = f"{text} | stop~{stop:.2f} est RR {self.cfg.rr_estimate:.2f}"

        self._send_telegram(text)
        if include_chart and normalized_action in {"LONG", "SHORT"}:
            self._send_alert_chart(local_dt, normalized_action)
        return {
            "ok": True,
            "grade": normalized_grade,
            "action": normalized_action,
            "chart_sent": bool(include_chart and normalized_action in {"LONG", "SHORT"}),
            "message": text,
        }

    def _format_alert(self, local_dt: datetime, direction: str, close: float, vwap: float) -> str:
        width = self._or_width()
        stop = self.state.or_low if direction == "LONG" else self.state.or_high
        reasons = "breakout+VWAP+retest hold"
        grade = "A+"
        return (
            f"{grade} {direction} {self.cfg.symbol} {local_dt.strftime('%H:%M')} CT | "
            f"OR {self.state.or_low:.2f}-{self.state.or_high:.2f} ({width:.2f}) | "
            f"entry~{close:.2f} stop~{stop:.2f} vwap~{vwap:.2f} | "
            f"est RR {self.cfg.rr_estimate:.2f} | {reasons}"
        )

    def _format_graded_alert(
        self,
        local_dt: datetime,
        action: str,
        grade: str,
        close: float,
        vwap: float,
        reasons: list[str],
    ) -> str:
        width = self._or_width()
        direction = action if action in {"LONG", "SHORT"} else "NO TRADE"
        stop = self.state.or_low if direction == "LONG" else self.state.or_high
        reason_text = "+".join(reasons) if reasons else "ruleset"
        text = (
            f"{grade} {direction} {self.cfg.symbol} {local_dt.strftime('%H:%M')} CT | "
            f"OR {self.state.or_low:.2f}-{self.state.or_high:.2f} ({width:.2f}) | "
            f"close~{close:.2f} vwap~{vwap:.2f} | {reason_text}"
        )
        if direction in {"LONG", "SHORT"} and stop is not None:
            text = f"{text} | stop~{stop:.2f} est RR {self.cfg.rr_estimate:.2f}"
        return text

    def _try_fire(self, local_dt: datetime, action: str, grade: str, close: float, vwap: float, reasons: list[str]):
        if action not in {"LONG", "SHORT"}:
            return None
        if self.state.alerts_sent >= self.cfg.max_alerts_per_day:
            return None
        if grade_rank(grade) < grade_rank(self.cfg.min_actionable_grade):
            return None
        already_sent_grade = self.state.fired_grade_by_direction.get(action)
        if already_sent_grade and grade_rank(already_sent_grade) >= grade_rank(grade):
            return None
        if self.cfg.rr_estimate < self.cfg.min_rr:
            return None
        alert_text = self._format_graded_alert(local_dt, action, grade, close, vwap, reasons)
        alert_id = f"{local_dt.date().isoformat()}-{action}-{grade}-{local_dt.strftime('%H%M')}"
        if alert_id == self.state.last_alert_id:
            return None
        # Backtest/offline mode may intentionally run without Telegram creds.
        if self.cfg.telegram_bot_token and self.cfg.telegram_chat_id:
            self._send_telegram(alert_text)
            self._send_alert_chart(local_dt, action)
        self.state.last_alert_id = alert_id
        self.state.alerts_sent += 1
        self.state.fired_directions.add(action)
        self.state.fired_grade_by_direction[action] = grade
        self.metrics["alerts_fired"] += 1
        self._log_alert(local_dt, action, close, vwap, alert_id, alert_text)
        return {
            "fired": True,
            "alert": alert_text,
            "alert_id": alert_id,
            "alerts_sent_today": self.state.alerts_sent,
        }

    def _maybe_fire_no_trade(self, local_dt: datetime, grade: str, close: float, vwap: float, reasons: list[str]):
        if not self.cfg.enable_no_trade_alerts:
            return None
        if self.state.bar_index - self.state.last_no_trade_alert_bar_index < max(1, self.cfg.no_trade_alert_interval_bars):
            return None
        alert_text = self._format_graded_alert(local_dt, "NO TRADE", grade, close, vwap, reasons)
        alert_id = f"{local_dt.date().isoformat()}-NO-TRADE-{grade}-{local_dt.strftime('%H%M')}"
        if alert_id == self.state.last_alert_id:
            return None
        if self.cfg.telegram_bot_token and self.cfg.telegram_chat_id:
            self._send_telegram(alert_text)
        self.state.last_alert_id = alert_id
        self.state.last_no_trade_alert_bar_index = self.state.bar_index
        self.metrics["no_trade_alerts_fired"] += 1
        self._log_alert(local_dt, "NO TRADE", close, vwap, alert_id, alert_text)
        return {"fired": True, "alert": alert_text, "alert_id": alert_id}

    def _decision_payload(self, decision: Decision) -> dict[str, Any]:
        return {
            "action": decision.action,
            "grade": decision.grade,
            "direction": decision.direction,
            "reasons": decision.reasons,
        }

    def on_bar(self, payload: dict) -> dict:
        required = ["open", "high", "low", "close", "vwap"]
        for field_name in required:
            if field_name not in payload:
                raise ValueError(f"Missing field: {field_name}")

        local_dt = self._to_local_dt(payload)
        t = local_dt.time()
        day_key = local_dt.date().isoformat()
        high = float(payload["high"])
        low = float(payload["low"])
        close = float(payload["close"])
        open_ = float(payload["open"])
        vwap = float(payload["vwap"])
        major_news = parse_bool(payload.get("major_news", False))
        self._log_bar(local_dt, open_, high, low, close, vwap, major_news)

        with self.lock:
            if self.state.day != day_key:
                self._reset_day(day_key)

            self.state.bar_index += 1
            label = local_dt.strftime("%H:%M")
            self.state.bars.append({"label": label, "close": close, "vwap": vwap})
            while len(self.state.bars) > max(10, self.cfg.chart_lookback_bars):
                self.state.bars.popleft()

            if self.cfg.or_start <= t < self.cfg.or_end:
                self.state.or_high = high if self.state.or_high is None else max(self.state.or_high, high)
                self.state.or_low = low if self.state.or_low is None else min(self.state.or_low, low)
                decision = Decision("NO TRADE", None, ["building_or"])
                return {
                    "ok": True,
                    "phase": "building_or",
                    "or_high": self.state.or_high,
                    "or_low": self.state.or_low,
                    "decision": self._decision_payload(decision),
                }

            if not self._eligible_time(t):
                decision = Decision("NO TRADE", None, ["outside_trade_window"])
                return {"ok": True, "phase": "outside_trade_window", "decision": self._decision_payload(decision)}

            if not self._or_ready():
                decision = Decision("NO TRADE", None, ["or_not_ready"])
                return {"ok": True, "phase": "or_not_ready", "decision": self._decision_payload(decision)}

            if not self._or_width_valid():
                decision = Decision("NO TRADE", "A-", ["or_width_invalid"])
                return {
                    "ok": True,
                    "phase": "or_width_invalid",
                    "or_width": self._or_width(),
                    "decision": self._decision_payload(decision),
                }

            if major_news:
                decision = Decision("NO TRADE", "A-", ["major_news_block"])
                return {"ok": True, "phase": "blocked_major_news", "decision": self._decision_payload(decision)}

            candle_size = self._candle_size(payload)
            if candle_size > self.cfg.max_breakout_candle_points:
                decision = Decision("NO TRADE", "A-", ["breakout_candle_too_large"])
                return {
                    "ok": True,
                    "phase": "breakout_candle_too_large",
                    "candle_size": candle_size,
                    "decision": self._decision_payload(decision),
                }

            # Step 1: breakout detection
            if self.state.watch is None:
                if close > self.state.or_high and close > vwap:
                    self.state.watch = BreakoutWatch("LONG", self.state.or_high, self.state.bar_index)
                    decision = Decision("LONG", "A", ["or_breakout_close", "vwap_aligned"], "LONG")
                    fired = self._try_fire(local_dt, "LONG", "A", close, vwap, decision.reasons)
                    response = {"ok": True, "phase": "watch_long_retest", "decision": self._decision_payload(decision)}
                    if fired:
                        response.update(fired)
                    return response
                if close < self.state.or_low and close < vwap:
                    self.state.watch = BreakoutWatch("SHORT", self.state.or_low, self.state.bar_index)
                    decision = Decision("SHORT", "A", ["or_breakout_close", "vwap_aligned"], "SHORT")
                    fired = self._try_fire(local_dt, "SHORT", "A", close, vwap, decision.reasons)
                    response = {"ok": True, "phase": "watch_short_retest", "decision": self._decision_payload(decision)}
                    if fired:
                        response.update(fired)
                    return response
                decision = Decision("NO TRADE", None, ["no_breakout"])
                fired = self._maybe_fire_no_trade(local_dt, "A-", close, vwap, ["no_breakout"])
                response = {"ok": True, "phase": "no_breakout", "decision": self._decision_payload(decision)}
                if fired:
                    response.update(fired)
                return response

            # Step 2: retest + confirmation
            watch = self.state.watch
            bars_elapsed = self.state.bar_index - watch.started_bar_index
            tol = self.cfg.retest_tolerance_points

            if bars_elapsed > self.cfg.retest_max_bars:
                self.state.watch = None
                decision = Decision("NO TRADE", "A-", ["retest_timeout"])
                fired = self._maybe_fire_no_trade(local_dt, "A-", close, vwap, decision.reasons)
                response = {"ok": True, "phase": "retest_timeout", "decision": self._decision_payload(decision)}
                if fired:
                    response.update(fired)
                return response

            if watch.direction == "LONG":
                if low < (self.state.or_low if self.state.or_low is not None else low):
                    self.state.watch = None
                    decision = Decision("NO TRADE", "A-", ["long_invalidated_opposite_or_breach"])
                    fired = self._maybe_fire_no_trade(local_dt, "A-", close, vwap, decision.reasons)
                    response = {
                        "ok": True,
                        "phase": "invalidated_long_opposite_or_breach",
                        "decision": self._decision_payload(decision),
                    }
                    if fired:
                        response.update(fired)
                    return response
                touched = (watch.level - tol) <= low <= (watch.level + tol)
                confirmed = close > watch.level and close > vwap
                if touched and confirmed:
                    self.state.watch = None
                    decision = Decision("LONG", "A+", ["retest_touched", "close_above_or", "vwap_aligned"], "LONG")
                    fired = self._try_fire(local_dt, "LONG", "A+", close, vwap, decision.reasons)
                    response = {
                        "ok": True,
                        "phase": "long_conditions_met_but_not_fired",
                        "decision": self._decision_payload(decision),
                    }
                    if fired:
                        response.update(fired)
                    return response
                decision = Decision("NO TRADE", "A-", ["waiting_retest_confirmation"])
                fired = self._maybe_fire_no_trade(local_dt, "A-", close, vwap, decision.reasons)
                response = {"ok": True, "phase": "watching_long_retest", "decision": self._decision_payload(decision)}
                if fired:
                    response.update(fired)
                return response

            if high > (self.state.or_high if self.state.or_high is not None else high):
                self.state.watch = None
                decision = Decision("NO TRADE", "A-", ["short_invalidated_opposite_or_breach"])
                fired = self._maybe_fire_no_trade(local_dt, "A-", close, vwap, decision.reasons)
                response = {
                    "ok": True,
                    "phase": "invalidated_short_opposite_or_breach",
                    "decision": self._decision_payload(decision),
                }
                if fired:
                    response.update(fired)
                return response
            touched = (watch.level - tol) <= high <= (watch.level + tol)
            confirmed = close < watch.level and close < vwap
            if touched and confirmed:
                self.state.watch = None
                decision = Decision("SHORT", "A+", ["retest_touched", "close_below_or", "vwap_aligned"], "SHORT")
                fired = self._try_fire(local_dt, "SHORT", "A+", close, vwap, decision.reasons)
                response = {
                    "ok": True,
                    "phase": "short_conditions_met_but_not_fired",
                    "decision": self._decision_payload(decision),
                }
                if fired:
                    response.update(fired)
                return response
            decision = Decision("NO TRADE", "A-", ["waiting_retest_confirmation"])
            fired = self._maybe_fire_no_trade(local_dt, "A-", close, vwap, decision.reasons)
            response = {"ok": True, "phase": "watching_short_retest", "decision": self._decision_payload(decision)}
            if fired:
                response.update(fired)
            return response

    def snapshot(self) -> dict:
        with self.lock:
            return {
                "day": self.state.day,
                "or_high": self.state.or_high,
                "or_low": self.state.or_low,
                "or_width": self._or_width(),
                "alerts_sent": self.state.alerts_sent,
                "watch": None
                if self.state.watch is None
                else {
                    "direction": self.state.watch.direction,
                    "level": self.state.watch.level,
                    "started_bar_index": self.state.watch.started_bar_index,
                },
                "fired_directions": sorted(self.state.fired_directions),
                "fired_grade_by_direction": self.state.fired_grade_by_direction,
            }

    def metrics_snapshot(self) -> dict:
        with self.lock:
            uptime_seconds = int((datetime.now(self.tz) - self.started_at).total_seconds())
            return {
                "uptime_seconds": uptime_seconds,
                "metrics": dict(self.metrics),
                "recent_bar_keys_tracked": len(self.recent_bar_keys),
                "state_persistence_enabled": self.cfg.enable_state_persistence,
                "state_file": self.cfg.state_file,
            }

    def session_open_snapshot(self) -> dict:
        now_local = datetime.now(self.tz)
        now_t = now_local.time()
        in_or_window = self.cfg.or_start <= now_t < self.cfg.or_end
        in_trade_window = self.cfg.or_end <= now_t <= self.cfg.trade_end
        before_or = now_t < self.cfg.or_start
        after_trade = now_t > self.cfg.trade_end
        with self.lock:
            checks = [
                {
                    "name": "telegram_credentials_set",
                    "ok": bool(self.cfg.telegram_bot_token and self.cfg.telegram_chat_id),
                    "detail": "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID present",
                },
                {
                    "name": "runtime_state_persistence",
                    "ok": bool(self.cfg.enable_state_persistence),
                    "detail": f"enabled={self.cfg.enable_state_persistence} file={self.cfg.state_file}",
                },
                {
                    "name": "or_window_status",
                    "ok": True,
                    "detail": f"OR {self.cfg.or_start.strftime('%H:%M')}-{self.cfg.or_end.strftime('%H:%M')} CT",
                },
                {
                    "name": "trade_window_status",
                    "ok": True,
                    "detail": f"Trade {self.cfg.or_end.strftime('%H:%M')}-{self.cfg.trade_end.strftime('%H:%M')} CT",
                },
                {
                    "name": "or_ready",
                    "ok": self._or_ready(),
                    "detail": "OR high/low available",
                },
            ]
            return {
                "now_local": now_local.isoformat(),
                "symbol": self.cfg.symbol,
                "timezone": self.cfg.timezone,
                "window_phase": (
                    "before_or"
                    if before_or
                    else "in_or_window"
                    if in_or_window
                    else "in_trade_window"
                    if in_trade_window
                    else "after_trade_window"
                    if after_trade
                    else "outside_window"
                ),
                "or_high": self.state.or_high,
                "or_low": self.state.or_low,
                "or_width": self._or_width(),
                "alerts_sent_today": self.state.alerts_sent,
                "checks": checks,
                "next_actions": [
                    "Verify bridge health at /health on port 9000.",
                    "Verify tunnel endpoint returns 200 on /health.",
                    "Trigger one TradingView test alert and confirm /last-bar updates.",
                ],
            }

    def morning_test_snapshot(self) -> dict:
        now_local = datetime.now(self.tz)
        synthetic_price = 100.0
        synthetic_payload = {
            "ts": now_local.astimezone(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z"),
            "open": synthetic_price,
            "high": synthetic_price + 0.5,
            "low": synthetic_price - 0.5,
            "close": synthetic_price + 0.1,
            "vwap": synthetic_price,
            "major_news": False,
        }
        checks = []

        bridge_ok = False
        bridge_error = ""
        bridge_payload = {}
        try:
            bridge_payload = self._http_get_json(self.cfg.bridge_health_url, timeout=5)
            bridge_ok = bool(bridge_payload.get("ok"))
        except Exception as exc:
            bridge_error = str(exc)
        checks.append(
            {
                "name": "bridge_health",
                "ok": bridge_ok,
                "detail": self.cfg.bridge_health_url if bridge_ok else f"{self.cfg.bridge_health_url} ({bridge_error})",
            }
        )

        public_health_ok = None
        public_health_error = ""
        public_health_payload = {}
        if self.cfg.public_bridge_health_url:
            try:
                public_health_payload = self._http_get_json(self.cfg.public_bridge_health_url, timeout=7)
                public_health_ok = bool(public_health_payload.get("ok"))
            except Exception as exc:
                public_health_ok = False
                public_health_error = str(exc)
            checks.append(
                {
                    "name": "public_tunnel_health",
                    "ok": public_health_ok,
                    "detail": self.cfg.public_bridge_health_url if public_health_ok else f"{self.cfg.public_bridge_health_url} ({public_health_error})",
                }
            )

        ingest_ok = False
        ingest_error = ""
        ingest_result = {}
        try:
            ingest_result, _ = self.ingest_bar(synthetic_payload)
            ingest_ok = True
        except Exception as exc:
            self.metrics["bar_errors"] += 1
            ingest_error = str(exc)
        checks.append(
            {
                "name": "local_bar_ingest",
                "ok": ingest_ok,
                "detail": "synthetic /bar ingest succeeded" if ingest_ok else ingest_error,
            }
        )

        last_bar = self.last_bar_snapshot()
        last_bar_ok = bool(last_bar.get("ts_local"))
        checks.append(
            {
                "name": "last_bar_updated",
                "ok": last_bar_ok,
                "detail": last_bar.get("ts_local", ""),
            }
        )

        all_ok = all(bool(c.get("ok")) for c in checks if c.get("ok") is not None)
        return {
            "now_local": now_local.isoformat(),
            "symbol": self.cfg.symbol,
            "all_checks_passed": all_ok,
            "session_open": self.session_open_snapshot(),
            "checks": checks,
            "bridge_payload": bridge_payload,
            "public_bridge_payload": public_health_payload,
            "ingest_result": ingest_result,
            "last_bar": last_bar,
        }

    def set_last_bar(self, local_dt: datetime, payload: dict, result: dict):
        with self.lock:
            self.state.last_bar_local_ts = local_dt.isoformat()
            self.state.last_bar_payload = dict(payload)
            self.state.last_bar_result = dict(result)
        self._save_runtime_state()

    def last_bar_snapshot(self) -> dict:
        with self.lock:
            return {
                "ts_local": self.state.last_bar_local_ts,
                "payload": self.state.last_bar_payload,
                "result": self.state.last_bar_result,
            }


CFG = Config()
ENGINE = OrbEngine(CFG)


class Handler(BaseHTTPRequestHandler):
    def _json_response(self, code: int, payload: dict):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = parse.urlsplit(self.path)
        path = parsed.path
        query = parse.parse_qs(parsed.query)

        if path == "/health":
            self._json_response(200, {"ok": True, "service": "orb-telegram-bot"})
            return
        if path == "/state":
            self._json_response(200, {"ok": True, "state": ENGINE.snapshot()})
            return
        if path == "/metrics":
            self._json_response(200, {"ok": True, "metrics": ENGINE.metrics_snapshot()})
            return
        if path == "/session-open":
            self._json_response(200, {"ok": True, "session_open": ENGINE.session_open_snapshot()})
            return
        if path == "/morning-test":
            self._json_response(200, {"ok": True, "morning_test": ENGINE.morning_test_snapshot()})
            return
        if path == "/last-bar":
            self._json_response(200, {"ok": True, "last_bar": ENGINE.last_bar_snapshot()})
            return
        if path == "/debug-config":
            self._json_response(
                200,
                {
                    "ok": True,
                    "cwd": os.getcwd(),
                    "env_file_exists_here": os.path.exists(".env"),
                    "symbol": CFG.symbol,
                    "timezone": CFG.timezone,
                    "telegram_token_set": bool(CFG.telegram_bot_token),
                    "telegram_chat_id_set": bool(CFG.telegram_chat_id),
                    "enable_csv_logging": CFG.enable_csv_logging,
                    "log_dir": CFG.log_dir,
                    "enable_state_persistence": CFG.enable_state_persistence,
                    "state_file": CFG.state_file,
                },
            )
            return
        if path == "/test-telegram":
            try:
                result = ENGINE._send_telegram("ORB bot Telegram connectivity test")
                self._json_response(200, {"ok": True, "telegram": result})
            except Exception as exc:
                self._json_response(400, {"ok": False, "error": str(exc)})
            return
        if path == "/test-telegram-chart":
            try:
                with ENGINE.lock:
                    if len(ENGINE.state.bars) < 5:
                        now = datetime.now(ENGINE.tz).replace(second=0, microsecond=0)
                        base = 5200.0
                        for i in range(12):
                            ENGINE.state.bars.append(
                                {
                                    "label": now.strftime("%H:%M"),
                                    "close": round(base + (i * 0.5), 2),
                                    "vwap": round(base + (i * 0.4), 2),
                                }
                            )
                            now += timedelta(minutes=1)
                        ENGINE.state.or_high = ENGINE.state.or_high or 5204.0
                        ENGINE.state.or_low = ENGINE.state.or_low or 5198.0
                ENGINE._send_alert_chart(datetime.now(ENGINE.tz), "TEST")
                self._json_response(200, {"ok": True, "result": "chart_sent"})
            except Exception as exc:
                self._json_response(400, {"ok": False, "error": str(exc)})
            return
        if path == "/test-grade":
            grade = query.get("grade", ["A+"])[0]
            action = query.get("action", ["LONG"])[0]
            chart = parse_bool(query.get("chart", ["false"])[0])
            try:
                result = ENGINE.send_test_grade_alert(grade=grade, action=action, include_chart=chart)
                self._json_response(200, result)
            except Exception as exc:
                self._json_response(400, {"ok": False, "error": str(exc)})
            return
        self._json_response(404, {"ok": False, "error": "Not found"})

    def do_POST(self):
        if self.path != "/bar":
            self._json_response(404, {"ok": False, "error": "Not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            payload = json.loads(raw)
            result, _ = ENGINE.ingest_bar(payload)
            self._json_response(200, {"ok": True, "result": result})
        except Exception as exc:
            ENGINE.metrics["bar_errors"] += 1
            self._json_response(400, {"ok": False, "error": str(exc)})

    def log_message(self, fmt: str, *args):
        return


def load_dotenv(path: str = ".env", override: bool = True):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip("\"").strip("'")
            if not key:
                continue
            if override or key not in os.environ or not str(os.environ.get(key, "")).strip():
                os.environ[key] = value


def main():
    load_dotenv()
    # Rebuild config after .env load.
    global CFG, ENGINE
    CFG = Config()
    ENGINE = OrbEngine(CFG)
    server = ThreadingHTTPServer((CFG.bind_host, CFG.bind_port), Handler)
    print(
        f"ORB Telegram bot listening on http://{CFG.bind_host}:{CFG.bind_port} "
        f"for symbol={CFG.symbol} timezone={CFG.timezone}"
    )
    print(
        "Config: "
        f"MIN_ACTIONABLE_GRADE={CFG.min_actionable_grade} "
        f"TRADE_END={CFG.trade_end.strftime('%H:%M')} "
        f"OR_MIN={CFG.or_min_points} "
        f"OR_MAX={CFG.or_max_points} "
        f"OR_WINDOW={CFG.or_start.strftime('%H:%M')}-{CFG.or_end.strftime('%H:%M')}"
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
