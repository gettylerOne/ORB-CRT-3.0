"""Unit tests for scripts/verify_delivery.py verdict logic and evidence generation.

Tests cover all verdict paths without requiring Docker or a running database.
"""
from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

# Add project root to path so scripts/ is importable
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from scripts.verify_delivery import evaluate_verdict, generate_evidence_file  # noqa: E402

UTC = ZoneInfo("UTC")

# ---------------------------------------------------------------------------
# Test fixtures / sample data
# ---------------------------------------------------------------------------

SAMPLE_ALERT = {
    "id": "42",
    "instrument": "MES1!",
    "strategy": "CRT-P8b",
    "alert_id": "alert-abc-123",
    "dedupe_key": "dk-abc-123",
    "provisional": "true",
    "direction": "SHORT",
    "entry": "6001.00",
    "stop": "6010.00",
    "target": "5990.00",
    "surfaced_at": "2026-03-25T14:30:00+00:00",
}

SAMPLE_DELIVERED_ATTEMPT = {
    "attempt_number": "1",
    "delivery_status": "delivered",
    "attempted_at": "2026-03-25T14:30:05+00:00",
    "sent_text": "Alert: MES1! SHORT entry=6001.00 stop=6010.00 target=5990.00",
}

SAMPLE_RETRY_PENDING_ATTEMPT = {
    "attempt_number": "1",
    "delivery_status": "retry_pending",
    "attempted_at": datetime.now(UTC).isoformat(),  # recent = within window
    "sent_text": "",
}

SAMPLE_EXPIRED_RETRY_ATTEMPT = {
    "attempt_number": "1",
    "delivery_status": "retry_pending",
    "attempted_at": (datetime.now(UTC) - timedelta(seconds=1000)).isoformat(),  # older than 900s window
    "sent_text": "",
}

SAMPLE_FAILED_TERMINAL_ATTEMPT = {
    "attempt_number": "1",
    "delivery_status": "failed_terminal",
    "attempted_at": "2026-03-25T14:30:05+00:00",
    "sent_text": "",
}


# ---------------------------------------------------------------------------
# Verdict logic tests
# ---------------------------------------------------------------------------

def test_trusted_success():
    """TRUSTED SUCCESS when: 1 alert, 1 delivered, dedupe_count=1, all fields in sent_text."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_DELIVERED_ATTEMPT],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "TRUSTED SUCCESS"
    assert result["checks"]["alert_exists"] == "PASS"
    assert result["checks"]["delivery_attempts_exist"] == "PASS"
    assert result["checks"]["content_match"] == "PASS"
    assert result["checks"]["no_duplicate_alert_events"] == "PASS"


def test_fail_no_alert():
    """FAIL with reason no_alert_found when alert is None."""
    result = evaluate_verdict(
        alert=None,
        attempts=[],
        dedupe_count=0,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "no_alert_found"
    assert result["checks"]["alert_exists"] == "FAIL"


def test_fail_no_alert_empty_dict():
    """FAIL with reason no_alert_found when alert is empty dict."""
    result = evaluate_verdict(
        alert={},
        attempts=[],
        dedupe_count=0,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "no_alert_found"


def test_fail_no_attempts():
    """FAIL with reason no_delivery_attempts when attempts list is empty."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "no_delivery_attempts"
    assert result["checks"]["alert_exists"] == "PASS"
    assert result["checks"]["delivery_attempts_exist"] == "FAIL"


def test_fail_duplicate_delivery():
    """FAIL with reason duplicate_delivery when more than 1 delivered attempt."""
    delivered_1 = dict(SAMPLE_DELIVERED_ATTEMPT)
    delivered_2 = dict(SAMPLE_DELIVERED_ATTEMPT, attempt_number="2")
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[delivered_1, delivered_2],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "duplicate_delivery"
    assert result["delivered_count"] == 2
    assert result["checks"]["no_duplicate_delivery"] == "FAIL"


def test_ambiguous_retry_pending_within_window():
    """AMBIGUOUS with reason retry_pending_within_window when retry_pending is recent."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_RETRY_PENDING_ATTEMPT],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "AMBIGUOUS"
    assert result["reason"] == "retry_pending_within_window"
    assert "Re-run after worker" in result["message"]
    assert result["age_seconds"] < 900


def test_fail_retry_window_expired():
    """FAIL with reason retry_window_expired when retry_pending attempt is older than window."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_EXPIRED_RETRY_ATTEMPT],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "retry_window_expired"
    assert result["age_seconds"] > 900


def test_ambiguous_content_mismatch():
    """AMBIGUOUS with reason content_mismatch when sent_text missing expected fields."""
    bad_attempt = dict(SAMPLE_DELIVERED_ATTEMPT, sent_text="Alert: DIFFERENT_INSTRUMENT LONG")
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[bad_attempt],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "AMBIGUOUS"
    assert result["reason"] == "content_mismatch"
    # instrument MES1! is not in the bad sent_text
    assert "instrument" in result["missing_fields"]


def test_fail_duplicate_alert_events():
    """FAIL with reason duplicate_alert_events when dedupe_count > 1."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_DELIVERED_ATTEMPT],
        dedupe_count=2,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "duplicate_alert_events"
    assert result["dedupe_count"] == 2
    assert result["checks"]["no_duplicate_alert_events"] == "FAIL"


def test_fail_all_attempts_failed_terminal():
    """FAIL with reason all_attempts_failed_terminal when no delivered and no retry_pending."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_FAILED_TERMINAL_ATTEMPT],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    assert result["verdict"] == "FAIL"
    assert result["reason"] == "all_attempts_failed_terminal"


# ---------------------------------------------------------------------------
# Evidence file generation tests
# ---------------------------------------------------------------------------

def test_evidence_file_generated(tmp_path):
    """generate_evidence_file creates a .md file in tmp dir with correct filename pattern."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_DELIVERED_ATTEMPT],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    evidence_path = generate_evidence_file(result, tmp_path)

    assert evidence_path.exists()
    assert evidence_path.suffix == ".md"
    # Filename pattern: YYYYMMDD-HHMMSS-verify-<instrument>.md
    assert "verify-" in evidence_path.name
    assert evidence_path.name.endswith(".md")
    content = evidence_path.read_text(encoding="utf-8")
    assert "VERDICT:" in content


def test_evidence_file_contains_required_fields(tmp_path):
    """Generated evidence file contains all required sections and fields."""
    result = evaluate_verdict(
        alert=SAMPLE_ALERT,
        attempts=[SAMPLE_DELIVERED_ATTEMPT],
        dedupe_count=1,
        retry_window_seconds=900,
    )
    evidence_path = generate_evidence_file(result, tmp_path)
    content = evidence_path.read_text(encoding="utf-8")

    required_strings = [
        "Generated:",
        "Environment:",
        "Alert Event ID:",
        "## Delivery Attempt Evidence",
        "## Duplicate Check",
        "## Content Check",
        "**VERDICT:",
    ]
    for required in required_strings:
        assert required in content, f"Missing required string in evidence file: {required!r}"


def test_evidence_file_fail_verdict(tmp_path):
    """Evidence file correctly records FAIL verdict for missing alert."""
    result = evaluate_verdict(
        alert=None,
        attempts=[],
        dedupe_count=0,
        retry_window_seconds=900,
    )
    evidence_path = generate_evidence_file(result, tmp_path)
    content = evidence_path.read_text(encoding="utf-8")
    assert "FAIL" in content
    assert "VERDICT: FAIL" in content
