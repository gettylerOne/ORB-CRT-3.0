#!/usr/bin/env python3
"""Delivery verification CLI script.

Operator tool for verifying alert delivery correctness from persisted DB evidence.
Queries alert_events and alert_delivery_attempts via psql subprocess, evaluates a
TRUSTED SUCCESS / AMBIGUOUS / FAIL verdict, generates a timestamped evidence
Markdown file, and prints a terminal summary.

Usage:
    python scripts/verify_delivery.py --alert-event-id 42
    python scripts/verify_delivery.py --instrument MES1! --date 2026-03-25

Exit codes:
    0 - DELIVERY VERDICT: TRUSTED SUCCESS
    1 - DELIVERY VERDICT: AMBIGUOUS or FAIL
    2 - Usage error (no arguments provided)
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

CHICAGO = ZoneInfo("America/Chicago")
UTC = ZoneInfo("UTC")
DEFAULT_OUTPUT_DIR = Path("docs/runbooks/evidence")
DEFAULT_RETRY_WINDOW_SECONDS = 900

# Resolve project root (two levels up from scripts/)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_ENV_FILE = _PROJECT_ROOT / ".env"


# ---------------------------------------------------------------------------
# Environment helpers
# ---------------------------------------------------------------------------

def _read_env_value(name: str, default: str = "") -> str:
    """Parse .env file for a key=value pair, return value or default.

    Mirrors the _env_value() helper used in smoke tests.
    """
    if _ENV_FILE.exists():
        for line in _ENV_FILE.read_text().splitlines():
            if not line or line.lstrip().startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key.strip() == name:
                return value.strip()
    return default


# ---------------------------------------------------------------------------
# DB query helpers
# ---------------------------------------------------------------------------

def _psql(sql: str) -> list[str]:
    """Run a SQL query via docker compose exec postgres psql.

    Returns a list of pipe-delimited non-empty lines from stdout.
    Raises RuntimeError on non-zero exit (operator tool — not a test).
    """
    postgres_user = _read_env_value("POSTGRES_USER", "orbcrt")
    postgres_db = _read_env_value("POSTGRES_DB", "orbcrt_db")
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "postgres",
            "psql",
            "-U",
            postgres_user,
            "-d",
            postgres_db,
            "-t",
            "-A",
            "-F",
            "|",
            "-c",
            sql,
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"psql command failed (exit {result.returncode}): {result.stderr.strip()}"
        )
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _parse_alert_row(row: str) -> dict:
    """Parse a pipe-delimited alert_events row into a dict."""
    fields = [
        "id", "instrument", "strategy", "alert_id", "dedupe_key",
        "provisional", "direction", "entry", "stop", "target", "surfaced_at",
    ]
    parts = row.split("|")
    # Pad with empty strings if columns are missing
    parts += [""] * (len(fields) - len(parts))
    return dict(zip(fields, parts))


def _parse_delivery_row(row: str) -> dict:
    """Parse a pipe-delimited alert_delivery_attempts row into a dict.

    Columns: attempt_number, delivery_status, attempted_at, sent_text
    sent_text is a JSONB provider_response with a 'sent_text' key.
    """
    # Split into at most 4 parts (sent_text may contain pipes in JSON)
    parts = row.split("|", 3)
    parts += [""] * (4 - len(parts))
    attempt_number, delivery_status, attempted_at, raw_response = parts

    # Extract sent_text from provider_response JSONB
    sent_text = ""
    if raw_response.strip():
        try:
            resp = json.loads(raw_response)
            if isinstance(resp, dict):
                sent_text = resp.get("sent_text", "")
        except (json.JSONDecodeError, ValueError):
            sent_text = raw_response  # fallback: use raw value

    return {
        "attempt_number": attempt_number,
        "delivery_status": delivery_status,
        "attempted_at": attempted_at,
        "sent_text": sent_text,
    }


def query_alert_event(
    alert_event_id: int | None,
    instrument: str | None,
    date_filter: str | None,
) -> list[dict]:
    """Query alert_events table and return a list of alert dicts.

    If alert_event_id provided: query by id.
    If instrument provided: query by instrument (optionally filtered by date).
    Returns list of dicts with keys matching alert_events columns.
    """
    select = (
        "SELECT id, instrument, strategy, alert_id, dedupe_key, provisional, "
        "direction, entry, stop, target, surfaced_at "
        "FROM alert_events"
    )

    if alert_event_id is not None:
        sql = f"{select} WHERE id = {alert_event_id};"
    elif instrument is not None:
        # Sanitize instrument for SQL (avoid injection; instrument names are
        # alphanumeric + punctuation only in this system)
        safe_instrument = instrument.replace("'", "''")
        if date_filter:
            safe_date = date_filter.replace("'", "''")
            sql = (
                f"{select} WHERE instrument = '{safe_instrument}' "
                f"AND surfaced_at::date = '{safe_date}' "
                "ORDER BY surfaced_at DESC;"
            )
        else:
            sql = (
                f"{select} WHERE instrument = '{safe_instrument}' "
                "ORDER BY surfaced_at DESC LIMIT 10;"
            )
    else:
        return []

    rows = _psql(sql)
    return [_parse_alert_row(r) for r in rows]


def query_delivery_attempts(alert_event_id: int) -> list[dict]:
    """Query alert_delivery_attempts for a given alert_event_id.

    Returns list of dicts with keys: attempt_number, delivery_status, attempted_at, sent_text.
    """
    sql = (
        "SELECT attempt_number, delivery_status, attempted_at, provider_response "
        "FROM alert_delivery_attempts "
        f"WHERE alert_event_id = {alert_event_id} "
        "ORDER BY attempt_number;"
    )
    rows = _psql(sql)
    return [_parse_delivery_row(r) for r in rows]


def query_dedupe_count(dedupe_key: str) -> int:
    """Return count of alert_events rows with the given dedupe_key."""
    safe_key = dedupe_key.replace("'", "''")
    sql = f"SELECT count(*) FROM alert_events WHERE dedupe_key = '{safe_key}';"
    rows = _psql(sql)
    if rows:
        try:
            return int(rows[0])
        except ValueError:
            return 0
    return 0


# ---------------------------------------------------------------------------
# Verdict logic (pure function — no DB calls)
# ---------------------------------------------------------------------------

def evaluate_verdict(
    alert: dict | None,
    attempts: list[dict],
    dedupe_count: int,
    retry_window_seconds: int = DEFAULT_RETRY_WINDOW_SECONDS,
) -> dict:
    """Evaluate delivery verdict from alert and delivery attempt data.

    This is a pure function — no DB calls are made here.

    Args:
        alert: A single alert_events row dict (or None/empty if not found).
        attempts: List of alert_delivery_attempts row dicts.
        dedupe_count: Number of alert_events rows with the same dedupe_key.
        retry_window_seconds: Seconds within which a retry_pending attempt is
            considered "within window" vs. expired.

    Returns:
        A dict with key "verdict" set to "TRUSTED SUCCESS", "AMBIGUOUS", or "FAIL",
        plus supporting fields (reason, checks, alert, attempts, dedupe_count).
    """
    checks: dict[str, str] = {}

    # Check 1: alert exists
    if not alert:
        checks["alert_exists"] = "FAIL"
        return {
            "verdict": "FAIL",
            "reason": "no_alert_found",
            "alert": alert,
            "attempts": attempts,
            "dedupe_count": dedupe_count,
            "checks": checks,
        }
    checks["alert_exists"] = "PASS"

    # Check 2: delivery attempts exist
    if not attempts:
        checks["delivery_attempts_exist"] = "FAIL"
        return {
            "verdict": "FAIL",
            "reason": "no_delivery_attempts",
            "alert": alert,
            "attempts": attempts,
            "dedupe_count": dedupe_count,
            "checks": checks,
        }
    checks["delivery_attempts_exist"] = "PASS"

    delivered = [a for a in attempts if a["delivery_status"] == "delivered"]
    retry_pending = [a for a in attempts if a["delivery_status"] == "retry_pending"]

    # Check 3: duplicate delivery
    if len(delivered) > 1:
        checks["no_duplicate_delivery"] = "FAIL"
        return {
            "verdict": "FAIL",
            "reason": "duplicate_delivery",
            "delivered_count": len(delivered),
            "alert": alert,
            "attempts": attempts,
            "dedupe_count": dedupe_count,
            "checks": checks,
        }
    checks["no_duplicate_delivery"] = "PASS" if len(delivered) <= 1 else "FAIL"

    # Check 4: delivery status
    if len(delivered) == 0:
        if retry_pending:
            # Find the most recent retry_pending attempt
            latest_retry = max(
                retry_pending,
                key=lambda a: a.get("attempted_at", ""),
            )
            attempted_at_str = latest_retry.get("attempted_at", "")
            try:
                # Parse ISO timestamp (handles both +00:00 and Z suffixes)
                attempted_at_str_clean = attempted_at_str.replace("Z", "+00:00")
                attempted_at_dt = datetime.fromisoformat(attempted_at_str_clean)
                # Ensure timezone-aware
                if attempted_at_dt.tzinfo is None:
                    attempted_at_dt = attempted_at_dt.replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                age_seconds = (now - attempted_at_dt).total_seconds()
            except (ValueError, TypeError):
                # Cannot parse timestamp — treat as expired
                age_seconds = retry_window_seconds + 1

            if age_seconds > retry_window_seconds:
                checks["retry_status"] = "FAIL"
                return {
                    "verdict": "FAIL",
                    "reason": "retry_window_expired",
                    "age_seconds": int(age_seconds),
                    "retry_window_seconds": retry_window_seconds,
                    "alert": alert,
                    "attempts": attempts,
                    "dedupe_count": dedupe_count,
                    "checks": checks,
                }
            else:
                checks["retry_status"] = "AMBIGUOUS"
                return {
                    "verdict": "AMBIGUOUS",
                    "reason": "retry_pending_within_window",
                    "message": "Retry pending, within window. Re-run after worker next cycle.",
                    "age_seconds": int(age_seconds),
                    "retry_window_seconds": retry_window_seconds,
                    "alert": alert,
                    "attempts": attempts,
                    "dedupe_count": dedupe_count,
                    "checks": checks,
                }
        else:
            # No delivered, no retry_pending — all failed_terminal
            checks["retry_status"] = "FAIL"
            return {
                "verdict": "FAIL",
                "reason": "all_attempts_failed_terminal",
                "alert": alert,
                "attempts": attempts,
                "dedupe_count": dedupe_count,
                "checks": checks,
            }

    # Exactly 1 delivered attempt
    checks["retry_status"] = "PASS"
    delivered_attempt = delivered[0]
    sent_text = delivered_attempt.get("sent_text", "")

    # Check 5: content verification
    expected_fields = {
        "instrument": alert.get("instrument", ""),
        "direction": alert.get("direction", ""),
        "entry": alert.get("entry", ""),
        "stop": alert.get("stop", ""),
        "target": alert.get("target", ""),
    }
    missing_fields = [
        field_name
        for field_name, field_value in expected_fields.items()
        if field_value and field_value not in sent_text
    ]

    if missing_fields:
        checks["content_match"] = "FAIL"
        return {
            "verdict": "AMBIGUOUS",
            "reason": "content_mismatch",
            "missing_fields": missing_fields,
            "sent_text": sent_text,
            "alert": alert,
            "attempts": attempts,
            "dedupe_count": dedupe_count,
            "checks": checks,
        }
    checks["content_match"] = "PASS"

    # Check 6: duplicate alert events via dedupe_key
    if dedupe_count > 1:
        checks["no_duplicate_alert_events"] = "FAIL"
        return {
            "verdict": "FAIL",
            "reason": "duplicate_alert_events",
            "dedupe_count": dedupe_count,
            "alert": alert,
            "attempts": attempts,
            "checks": checks,
        }
    checks["no_duplicate_alert_events"] = "PASS"

    return {
        "verdict": "TRUSTED SUCCESS",
        "alert": alert,
        "attempts": attempts,
        "dedupe_count": dedupe_count,
        "checks": checks,
    }


# ---------------------------------------------------------------------------
# Evidence file generation
# ---------------------------------------------------------------------------

def _get_git_sha() -> str:
    """Return current git HEAD SHA (short), or 'unknown' on failure."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return "unknown"


def generate_evidence_file(result: dict, output_dir: Path) -> Path:
    """Generate a timestamped Markdown evidence file for the verification result.

    Args:
        result: The dict returned by evaluate_verdict().
        output_dir: Directory where the evidence file will be written.

    Returns:
        Path to the generated evidence file.
    """
    alert = result.get("alert") or {}
    attempts = result.get("attempts", [])
    dedupe_count = result.get("dedupe_count", 0)
    verdict = result.get("verdict", "FAIL")
    reason = result.get("reason", "")
    checks = result.get("checks", {})

    instrument = alert.get("instrument", "unknown")
    instrument_safe = re.sub(r"[^a-zA-Z0-9]", "-", instrument)

    now_chicago = datetime.now(CHICAGO)
    timestamp_str = now_chicago.strftime("%Y%m%d-%H%M%S")
    iso_timestamp = now_chicago.isoformat()

    env_profile = _read_env_value("ENV_PROFILE", "unknown")
    telegram_mode = _read_env_value("TELEGRAM_MODE", "unknown")
    git_sha = _get_git_sha()

    filename = f"{timestamp_str}-verify-{instrument_safe}.md"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / filename

    lines: list[str] = []

    lines.append("# Delivery Verification Evidence Record")
    lines.append("")
    lines.append(f"**Generated:** {iso_timestamp}")
    lines.append(f"**Environment:** env_profile={env_profile} | telegram_mode={telegram_mode}")
    lines.append(f"**Git SHA:** {git_sha}")
    lines.append(f"**Alert Event ID:** {alert.get('id', 'N/A')}")
    lines.append(f"**Instrument:** {instrument}")
    lines.append("")

    lines.append("## Expected Behavior")
    lines.append("")
    if verdict == "TRUSTED SUCCESS":
        lines.append(
            f"Alert for {instrument} should have exactly one delivered attempt "
            "with correct content (instrument, direction, entry, stop, target in sent_text) "
            "and no duplicate alert events for the same dedupe_key."
        )
    else:
        lines.append(
            f"Alert for {instrument} delivery correctness verification. "
            f"Verdict: {verdict}"
            + (f" — {reason}" if reason else "")
        )
    lines.append("")

    lines.append("## Alert Event Evidence")
    lines.append("")
    if alert:
        lines.append("| Field | Value |")
        lines.append("|-------|-------|")
        for field in [
            "id", "instrument", "strategy", "alert_id", "dedupe_key",
            "provisional", "direction", "entry", "stop", "target", "surfaced_at",
        ]:
            lines.append(f"| {field} | {alert.get(field, '')} |")
    else:
        lines.append("No alert event found.")
    lines.append("")

    lines.append("## Delivery Attempt Evidence")
    lines.append("")
    if attempts:
        lines.append("| attempt_number | delivery_status | attempted_at | sent_text |")
        lines.append("|----------------|-----------------|--------------|-----------|")
        for attempt in attempts:
            sent = attempt.get("sent_text", "")
            # Truncate long sent_text for readability
            if len(sent) > 100:
                sent = sent[:97] + "..."
            lines.append(
                f"| {attempt.get('attempt_number', '')} "
                f"| {attempt.get('delivery_status', '')} "
                f"| {attempt.get('attempted_at', '')} "
                f"| {sent} |"
            )
    else:
        lines.append("No delivery attempts found.")
    lines.append("")

    lines.append("## Duplicate Check")
    lines.append("")
    dedupe_key = alert.get("dedupe_key", "N/A")
    duplicate_status = "PASS" if dedupe_count == 1 else "FAIL" if dedupe_count > 1 else "N/A"
    lines.append(f"dedupe_key=`{dedupe_key}`, count={dedupe_count}. **{duplicate_status}**")
    lines.append("")

    lines.append("## Content Check")
    lines.append("")
    if alert and attempts:
        delivered_attempts = [a for a in attempts if a.get("delivery_status") == "delivered"]
        if delivered_attempts:
            sent_text = delivered_attempts[0].get("sent_text", "")
            expected_fields = {
                "instrument": alert.get("instrument", ""),
                "direction": alert.get("direction", ""),
                "entry": alert.get("entry", ""),
                "stop": alert.get("stop", ""),
                "target": alert.get("target", ""),
            }
            for field_name, field_value in expected_fields.items():
                found = field_value in sent_text if field_value else False
                status_icon = "PASS" if found else "FAIL"
                lines.append(f"- {field_name}=`{field_value}`: **{status_icon}**")
        else:
            lines.append("No delivered attempt — content check not applicable.")
    else:
        lines.append("Insufficient data for content check.")
    lines.append("")

    lines.append("## Checks Summary")
    lines.append("")
    lines.append("| Check | Result |")
    lines.append("|-------|--------|")
    for check_name, check_result in checks.items():
        lines.append(f"| {check_name} | {check_result} |")
    lines.append("")

    lines.append("---")
    lines.append(f"**VERDICT: {verdict}**")
    if reason:
        lines.append(f"  Reason: {reason}")
    if "missing_fields" in result:
        lines.append(f"  Missing content fields: {', '.join(result['missing_fields'])}")
    if "message" in result:
        lines.append(f"  Message: {result['message']}")
    lines.append("")

    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


# ---------------------------------------------------------------------------
# Terminal summary
# ---------------------------------------------------------------------------

def _print_terminal_summary(result: dict, evidence_path: Path) -> None:
    """Print a concise terminal summary for the operator."""
    verdict = result.get("verdict", "FAIL")
    reason = result.get("reason", "")
    alert = result.get("alert") or {}
    attempts = result.get("attempts", [])
    checks = result.get("checks", {})

    print()
    print("=" * 60)
    print(f"  DELIVERY VERDICT: {verdict}")
    if reason:
        print(f"  Reason: {reason}")
    print("=" * 60)
    print()

    if alert:
        print(f"  Alert Event ID : {alert.get('id', 'N/A')}")
        print(f"  Instrument     : {alert.get('instrument', 'N/A')}")
        print(f"  Direction      : {alert.get('direction', 'N/A')}")
        print(f"  Entry          : {alert.get('entry', 'N/A')}")
        print(f"  Stop           : {alert.get('stop', 'N/A')}")
        print(f"  Target         : {alert.get('target', 'N/A')}")
        print()

    print("  Checks:")
    for check_name, check_result in checks.items():
        marker = "+" if check_result == "PASS" else ("~" if check_result == "AMBIGUOUS" else "-")
        print(f"    [{marker}] {check_name}: {check_result}")
    print()

    print(f"  Delivery attempts: {len(attempts)}")
    for attempt in attempts:
        print(
            f"    Attempt #{attempt.get('attempt_number', '?')}: "
            f"{attempt.get('delivery_status', '?')} at {attempt.get('attempted_at', '?')}"
        )
    print()

    print(f"  Evidence file: {evidence_path}")
    print()


# ---------------------------------------------------------------------------
# CLI entrypoint
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Verify alert delivery correctness from persisted DB evidence.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/verify_delivery.py --alert-event-id 42
  python scripts/verify_delivery.py --instrument MES1! --date 2026-03-25
  python scripts/verify_delivery.py --instrument MES1! --output-dir /tmp/evidence

Exit codes:
    0 - DELIVERY VERDICT: TRUSTED SUCCESS
    1 - DELIVERY VERDICT: AMBIGUOUS or FAIL
    2 - Usage error (no arguments provided)
""",
    )
    parser.add_argument(
        "--alert-event-id",
        type=int,
        default=None,
        help="Alert event ID to verify (from alert_events.id).",
    )
    parser.add_argument(
        "--instrument",
        type=str,
        default=None,
        help="Instrument symbol to look up (e.g. MES1!). Use with --date to narrow results.",
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        metavar="YYYY-MM-DD",
        help="Filter by surfaced_at date (used with --instrument).",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(DEFAULT_OUTPUT_DIR),
        help=f"Directory for generated evidence files (default: {DEFAULT_OUTPUT_DIR}).",
    )
    parser.add_argument(
        "--retry-window",
        type=int,
        default=DEFAULT_RETRY_WINDOW_SECONDS,
        help=f"Retry window in seconds (default: {DEFAULT_RETRY_WINDOW_SECONDS}).",
    )

    args = parser.parse_args()

    if args.alert_event_id is None and args.instrument is None:
        parser.print_usage()
        print(
            "\nError: provide --alert-event-id or --instrument to identify the alert to verify.",
            file=sys.stderr,
        )
        sys.exit(2)

    output_dir = Path(args.output_dir)

    # Query DB
    try:
        alerts = query_alert_event(args.alert_event_id, args.instrument, args.date)
    except RuntimeError as exc:
        print(f"ERROR: Database query failed: {exc}", file=sys.stderr)
        print("Is the Docker stack running? Try: docker compose ps", file=sys.stderr)
        sys.exit(1)

    if not alerts:
        # No alert found — build minimal result for evidence file
        result = evaluate_verdict(None, [], 0, args.retry_window)
        evidence_path = generate_evidence_file(result, output_dir)
        _print_terminal_summary(result, evidence_path)
        sys.exit(1)

    # Use the first (most recent) alert found
    alert = alerts[0]
    alert_event_id = int(alert["id"])

    try:
        attempts = query_delivery_attempts(alert_event_id)
        dedupe_count = query_dedupe_count(alert.get("dedupe_key", ""))
    except RuntimeError as exc:
        print(f"ERROR: Database query failed: {exc}", file=sys.stderr)
        sys.exit(1)

    result = evaluate_verdict(alert, attempts, dedupe_count, args.retry_window)
    evidence_path = generate_evidence_file(result, output_dir)
    _print_terminal_summary(result, evidence_path)

    verdict = result.get("verdict", "FAIL")
    if verdict == "TRUSTED SUCCESS":
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()
