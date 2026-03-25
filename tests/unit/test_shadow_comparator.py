"""Unit tests for the shadow comparator module."""
from datetime import date
import os
import sys


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.shadow_comparator import (
    CRITICAL_COMPARISON_FIELDS,
    FieldDivergence,
    ShadowComparisonResult,
    compare_bar_results,
)


SESSION_DAY = date(2026, 3, 24)
RUN_ID = "test-run-uuid-1234"
RAW_BAR_ID = 42


def _result(
    orb_eligible=True,
    crt_eligible=True,
    orb_phase="watch_long_retest",
    crt_phase="no_pending_setup",
    route_phase="eligible_trade_window_no_alert",
    surfaced_strategies=None,
    suppression_reason=None,
):
    return {
        "orb_eligible": orb_eligible,
        "crt_eligible": crt_eligible,
        "orb_phase": orb_phase,
        "crt_phase": crt_phase,
        "route_phase": route_phase,
        "surfaced_strategies": surfaced_strategies or [],
        "suppression_reason": suppression_reason,
        "alert_id": "test-id",
        "surfaced_at": "2026-03-24T09:00:00",
        "decision_payload": {},
    }


class TestShadowComparator:

    def test_match_identical_results(self):
        """Returns verdict=MATCH when all critical fields are identical."""
        prod = _result()
        shadow = _result()
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "MATCH"
        assert result.has_critical_divergence is False
        assert result.critical_divergences == []

    def test_diverge_orb_eligible(self):
        """Returns verdict=DIVERGE with has_critical=True when orb_eligible differs."""
        prod = _result(orb_eligible=True)
        shadow = _result(orb_eligible=False)
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True
        critical_fields = [d.field for d in result.critical_divergences]
        assert "orb_eligible" in critical_fields

    def test_diverge_route_phase(self):
        """Returns verdict=DIVERGE with has_critical=True when route_phase differs."""
        prod = _result(route_phase="eligible_trade_window_no_alert")
        shadow = _result(route_phase="outside_eligible_trade_window")
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True
        critical_fields = [d.field for d in result.critical_divergences]
        assert "route_phase" in critical_fields

    def test_diverge_surfaced_strategies(self):
        """Returns verdict=DIVERGE with has_critical=True when surfaced_strategies differs."""
        prod = _result(surfaced_strategies=["ORB"])
        shadow = _result(surfaced_strategies=[])
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True
        critical_fields = [d.field for d in result.critical_divergences]
        assert "surfaced_strategies" in critical_fields

    def test_diverge_suppression_reason(self):
        """Returns verdict=DIVERGE with has_critical=True when suppression_reason differs."""
        prod = _result(suppression_reason=None)
        shadow = _result(suppression_reason="outside_trade_window")
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True
        critical_fields = [d.field for d in result.critical_divergences]
        assert "suppression_reason" in critical_fields

    def test_match_non_critical_only(self):
        """Returns verdict=MATCH when only non-critical fields differ."""
        prod = _result()
        shadow = _result()
        # Modify non-critical fields only
        prod["alert_id"] = "prod-alert-id"
        shadow["alert_id"] = "shadow-alert-id"
        prod["surfaced_at"] = "2026-03-24T09:00:00"
        shadow["surfaced_at"] = "2026-03-24T09:00:01"
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "MATCH"
        assert result.has_critical_divergence is False

    def test_field_divergence_contains_values(self):
        """critical_divergences list contains FieldDivergence with correct field, prod, shadow values."""
        prod = _result(orb_eligible=True)
        shadow = _result(orb_eligible=False)
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        orb_div = next(d for d in result.critical_divergences if d.field == "orb_eligible")
        assert orb_div.production_value is True
        assert orb_div.shadow_value is False
        assert orb_div.is_critical is True

    def test_critical_fields_exact_set(self):
        """CRITICAL_COMPARISON_FIELDS contains exactly the specified 7 fields."""
        expected = {
            "orb_eligible",
            "crt_eligible",
            "orb_phase",
            "crt_phase",
            "route_phase",
            "surfaced_strategies",
            "suppression_reason",
        }
        assert set(CRITICAL_COMPARISON_FIELDS) == expected

    def test_result_dataclass_fields(self):
        """ShadowComparisonResult has expected attributes."""
        prod = _result()
        shadow = _result()
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.raw_bar_id == RAW_BAR_ID
        assert result.session_day == SESSION_DAY
        assert result.run_id == RUN_ID
        assert isinstance(result.comparison_json, dict)
        assert isinstance(result.non_critical_divergences, list)

    def test_diverge_crt_eligible(self):
        """Returns verdict=DIVERGE with has_critical=True when crt_eligible differs."""
        prod = _result(crt_eligible=True)
        shadow = _result(crt_eligible=False)
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True

    def test_diverge_orb_phase(self):
        """Returns verdict=DIVERGE with has_critical=True when orb_phase differs."""
        prod = _result(orb_phase="watch_long_retest")
        shadow = _result(orb_phase="no_setup")
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True

    def test_diverge_crt_phase(self):
        """Returns verdict=DIVERGE with has_critical=True when crt_phase differs."""
        prod = _result(crt_phase="no_pending_setup")
        shadow = _result(crt_phase="crt_entry_admitted_waiting_progress")
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert result.verdict == "DIVERGE"
        assert result.has_critical_divergence is True

    def test_comparison_json_has_field_breakdown(self):
        """comparison_json contains per-field breakdown."""
        prod = _result(orb_eligible=True)
        shadow = _result(orb_eligible=False)
        result = compare_bar_results(RAW_BAR_ID, SESSION_DAY, RUN_ID, prod, shadow)
        assert "fields" in result.comparison_json
        assert "orb_eligible" in result.comparison_json["fields"]
