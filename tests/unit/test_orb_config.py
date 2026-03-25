import os
import sys
from decimal import Decimal


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.orb_config import MAX_ALERTS_PER_DAY
from app.orb_config import MAX_BREAKOUT_CANDLE_POINTS
from app.orb_config import MIN_ACTIONABLE_GRADE
from app.orb_config import MIN_RR
from app.orb_config import OR_MAX_POINTS
from app.orb_config import OR_MIN_POINTS
from app.orb_config import RETEST_MAX_BARS
from app.orb_config import RETEST_TOLERANCE_POINTS


def test_source_derived_orb_constants_are_locked():
    assert OR_MIN_POINTS == Decimal("4.0")
    assert OR_MAX_POINTS == Decimal("12.0")
    assert RETEST_TOLERANCE_POINTS == Decimal("1.0")
    assert MAX_BREAKOUT_CANDLE_POINTS == Decimal("6.0")
    assert MIN_RR == Decimal("1.5")
    assert RETEST_MAX_BARS == 3
    assert MIN_ACTIONABLE_GRADE == "A"
    assert MAX_ALERTS_PER_DAY == 3
