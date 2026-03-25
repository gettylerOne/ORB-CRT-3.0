from datetime import datetime
from datetime import timezone
from zoneinfo import ZoneInfo

from app.schemas import SessionClassification


CHICAGO_TZ = ZoneInfo("America/Chicago")


def classify_session(ts: datetime) -> SessionClassification:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    local_ts = ts.astimezone(CHICAGO_TZ)
    local_time = local_ts.timetz().replace(tzinfo=None)

    in_or_window = (
        (local_time.hour, local_time.minute) >= (8, 30)
        and (local_time.hour, local_time.minute) < (8, 45)
    )
    eligible_trade_window = (
        (local_time.hour, local_time.minute) >= (8, 45)
        and (local_time.hour, local_time.minute) < (10, 30)
    )

    if in_or_window:
        session_phase = "or_window"
        suppression_reason = None
    elif eligible_trade_window:
        session_phase = "eligible_trade_window"
        suppression_reason = None
    else:
        session_phase = "outside_trade_window"
        suppression_reason = "outside_trade_window"

    return SessionClassification(
        session_day=local_ts.date(),
        local_ts=local_ts,
        in_or_window=in_or_window,
        eligible_trade_window=eligible_trade_window,
        bar_closed=True,
        session_phase=session_phase,
        suppression_reason=suppression_reason,
    )
