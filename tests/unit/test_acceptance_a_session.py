"""
Acceptance tests A1-A3: Session and off-hours governance.

Maps to ACCEPTANCE_TEST_CASES.md scenarios:
  A1 - Off-hours bar blocks both strategies
  A2 - OR window bar blocks CRT
  A3 - Post-session bars produce no alerts
"""
from datetime import date
from datetime import datetime
from decimal import Decimal
import os
import sys
from zoneinfo import ZoneInfo


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.crt_schemas import CrtDecision
from app.orb_schemas import OrbDecision
from app.router import StrategyRouter
from app.schemas import EngineBarPayload
from app.session_clock import classify_session


CHICAGO = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")

_ANCHOR_DT = datetime(2026, 3, 24, 13, 50, tzinfo=UTC)


def _payload(ts_utc: datetime) -> EngineBarPayload:
    return EngineBarPayload(
        raw_bar_id=12,
        instrument="MES",
        ts=ts_utc,
        open=Decimal("100"),
        high=Decimal("101"),
        low=Decimal("99"),
        close=Decimal("100"),
        vwap=Decimal("100"),
        major_news=False,
    )


def _non_fired_orb(phase: str) -> OrbDecision:
    return OrbDecision(
        strategy_name="ORB",
        phase=phase,
        fired=False,
        decision_payload={},
        created_at=_ANCHOR_DT,
    )


def _non_fired_crt(phase: str) -> CrtDecision:
    return CrtDecision(
        strategy_name="CRT-P8b",
        phase=phase,
        fired=False,
        decision_payload={},
        created_at=_ANCHOR_DT,
        alert_id=None,
        alert_text=None,
    )


class TestA_SessionAndOffHours:
    """A1-A3: Session governance - off-hours, OR window, and post-session blocking."""

    def test_a1_off_hours_bar_blocks_both_strategies(self):
        """A1: Bar at 07:00 CT is outside all governed windows; router surfaces zero alerts."""
        # 12:00 UTC = 07:00 CT (off-hours, before OR window)
        ts = datetime(2026, 3, 24, 12, 0, tzinfo=UTC)
        classification = classify_session(ts)

        assert classification.eligible_trade_window is False
        assert classification.in_or_window is False
        assert classification.suppression_reason is not None

        router = StrategyRouter()
        result = router.route(
            _payload(ts),
            classification,
            _non_fired_orb("outside_trade_window"),
            _non_fired_crt("crt_blocked"),
        )

        assert len(result.surfaced_alerts) == 0
        assert result.orb_eligible is False
        assert result.crt_eligible is False

    def test_a2_or_window_bar_blocks_crt(self):
        """A2: Bar at 08:35 CT is in OR window; ORB builds OR, CRT is not eligible."""
        # 13:35 UTC = 08:35 CT (inside OR window 08:30-08:45)
        ts = datetime(2026, 3, 24, 13, 35, tzinfo=UTC)
        classification = classify_session(ts)

        assert classification.in_or_window is True
        assert classification.eligible_trade_window is False

        router = StrategyRouter()
        result = router.route(
            _payload(ts),
            classification,
            _non_fired_orb("building_or"),
            _non_fired_crt("crt_blocked"),
        )

        assert result.crt_eligible is False
        assert len(result.surfaced_alerts) == 0

    def test_a3_post_session_bar_produces_no_alerts(self):
        """A3: Bar at 11:00 CT is after the governed trade window; zero alerts surfaced."""
        # 16:00 UTC = 11:00 CT (after 10:30 trade window close)
        ts = datetime(2026, 3, 24, 16, 0, tzinfo=UTC)
        classification = classify_session(ts)

        assert classification.eligible_trade_window is False
        assert classification.suppression_reason is not None

        router = StrategyRouter()
        result = router.route(
            _payload(ts),
            classification,
            _non_fired_orb("outside_trade_window"),
            _non_fired_crt("crt_blocked"),
        )

        assert len(result.surfaced_alerts) == 0
