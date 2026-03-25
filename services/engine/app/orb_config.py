from dataclasses import dataclass
from datetime import time
from decimal import Decimal


OR_MIN_POINTS = Decimal("4.0")
OR_MAX_POINTS = Decimal("12.0")
RETEST_TOLERANCE_POINTS = Decimal("1.0")
MAX_BREAKOUT_CANDLE_POINTS = Decimal("6.0")
MIN_RR = Decimal("1.5")
RETEST_MAX_BARS = 3
MIN_ACTIONABLE_GRADE = "A"
MAX_ALERTS_PER_DAY = 3


@dataclass(frozen=True)
class OrbConfig:
    instrument: str = "/MES"
    timezone: str = "America/Chicago"
    or_start: time = time(hour=8, minute=30)
    or_end: time = time(hour=8, minute=45)
    trade_end: time = time(hour=10, minute=30)
    max_alerts_per_day: int = MAX_ALERTS_PER_DAY
    or_min_points: Decimal = OR_MIN_POINTS
    or_max_points: Decimal = OR_MAX_POINTS
    retest_tolerance_points: Decimal = RETEST_TOLERANCE_POINTS
    max_breakout_candle_points: Decimal = MAX_BREAKOUT_CANDLE_POINTS
    min_rr: Decimal = MIN_RR
    rr_estimate: Decimal = Decimal("1.8")
    retest_max_bars: int = RETEST_MAX_BARS
    min_actionable_grade: str = MIN_ACTIONABLE_GRADE
    enable_no_trade_alerts: bool = False
    no_trade_alert_interval_bars: int = 6
    enable_telegram_charts: bool = False
    chart_lookback_bars: int = 40
    enable_csv_logging: bool = False
    log_dir: str = "logs"
    enable_state_persistence: bool = False
    state_file: str = "logs/runtime_state.json"
    max_recent_bar_keys: int = 1000
