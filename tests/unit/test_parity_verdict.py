"""Unit tests for parity_verdict.evaluate_verdict() function.

Tests the in-memory verdict logic without any DB connection.
The evaluate_verdict function takes a list of comparison dicts and
returns a verdict dict indicating PASS or FAIL.
"""
import os
import sys


WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPTS_PATH = os.path.join(WORKSPACE_ROOT, "scripts")
if os.path.abspath(SCRIPTS_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(SCRIPTS_PATH))

from parity_verdict import evaluate_verdict


def _match_record(**kwargs) -> dict:
    base = {
        "verdict": "MATCH",
        "has_critical_divergence": False,
        "comparison_json": {"critical_divergence_count": 0, "non_critical_divergence_count": 0},
    }
    base.update(kwargs)
    return base


def _diverge_record(**kwargs) -> dict:
    base = {
        "verdict": "DIVERGE",
        "has_critical_divergence": True,
        "comparison_json": {
            "critical_divergence_count": 1,
            "non_critical_divergence_count": 0,
            "fields": {"route_phase": {"match": False, "critical": True}},
        },
    }
    base.update(kwargs)
    return base


class TestParityVerdict:
    """Tests for evaluate_verdict() logic - no DB required."""

    def test_pass_all_matching(self):
        """PASS when all 15 records have verdict=MATCH and no critical divergences."""
        comparisons = [_match_record() for _ in range(15)]
        result = evaluate_verdict(comparisons, min_bars=10)
        assert result["verdict"] == "PASS"
        assert result["total_bars"] == 15
        assert result["critical_divergences"] == 0

    def test_fail_critical_divergence(self):
        """FAIL when any record has has_critical_divergence=True."""
        comparisons = [_match_record() for _ in range(14)] + [_diverge_record()]
        result = evaluate_verdict(comparisons, min_bars=10)
        assert result["verdict"] == "FAIL"
        assert result["critical_divergences"] == 1
        assert result["total_bars"] == 15

    def test_fail_empty_table(self):
        """FAIL with reason=insufficient_data when comparisons list is empty."""
        result = evaluate_verdict([], min_bars=10)
        assert result["verdict"] == "FAIL"
        assert result["reason"] == "insufficient_data"
        assert "0" in result["detail"] or "Found 0" in result["detail"]

    def test_fail_insufficient_bars(self):
        """FAIL with reason=insufficient_data when fewer than min_bars records exist."""
        comparisons = [_match_record() for _ in range(5)]
        result = evaluate_verdict(comparisons, min_bars=10)
        assert result["verdict"] == "FAIL"
        assert result["reason"] == "insufficient_data"
        assert "5" in result["detail"]
        assert "10" in result["detail"]

    def test_pass_exact_min_bars(self):
        """PASS when exactly min_bars records exist and all match."""
        comparisons = [_match_record() for _ in range(10)]
        result = evaluate_verdict(comparisons, min_bars=10)
        assert result["verdict"] == "PASS"
        assert result["total_bars"] == 10

    def test_fail_includes_divergent_bar_summaries(self):
        """FAIL result includes divergent_bars list with per-bar summary."""
        comparisons = [_match_record() for _ in range(9)] + [_diverge_record()]
        result = evaluate_verdict(comparisons, min_bars=10)
        # 10 total bars but 1 critical divergence - should still FAIL
        assert result["verdict"] == "FAIL"
        assert "divergent_bars" in result
        assert len(result["divergent_bars"]) == 1

    def test_non_critical_only_still_passes(self):
        """PASS when records have non-critical divergences only (has_critical_divergence=False)."""
        comparisons = [
            _match_record(verdict="MATCH", has_critical_divergence=False)
            for _ in range(10)
        ]
        result = evaluate_verdict(comparisons, min_bars=10)
        assert result["verdict"] == "PASS"

    def test_multiple_critical_divergences(self):
        """FAIL with correct count when multiple records diverge critically."""
        comparisons = [_match_record() for _ in range(10)] + [_diverge_record() for _ in range(3)]
        result = evaluate_verdict(comparisons, min_bars=10)
        assert result["verdict"] == "FAIL"
        assert result["critical_divergences"] == 3
        assert result["total_bars"] == 13
