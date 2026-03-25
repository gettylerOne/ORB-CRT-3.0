#!/usr/bin/env python3
"""Parity verdict CLI script.

Standalone operator tool for evaluating shadow-run parity before production cutover.

Usage:
    python scripts/parity_verdict.py --db-url postgresql://... [--run-id RUN_ID] [--session-day DATE] [--min-bars N]

Exit codes:
    0 - PARITY VERDICT: PASS (zero critical divergences, sufficient bars)
    1 - PARITY VERDICT: FAIL (critical divergences found or insufficient data)
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import date
from typing import Any


def evaluate_verdict(comparisons: list[dict], min_bars: int = 10) -> dict:
    """Evaluate parity verdict from a list of shadow comparison records.

    Args:
        comparisons: List of dicts with keys: verdict, has_critical_divergence, comparison_json.
                     These match the schema of the shadow_comparisons table.
        min_bars: Minimum number of comparison records required to issue PASS. Default 10.

    Returns:
        A verdict dict with key "verdict" set to "PASS" or "FAIL", plus supporting detail fields.
    """
    if len(comparisons) < min_bars:
        return {
            "verdict": "FAIL",
            "reason": "insufficient_data",
            "detail": f"Found {len(comparisons)} bars, minimum required: {min_bars}",
        }

    critical = [c for c in comparisons if c.get("has_critical_divergence", False)]

    non_critical_count = sum(
        1 for c in comparisons
        if not c.get("has_critical_divergence", False) and c.get("verdict") == "DIVERGE"
    )

    if not critical:
        return {
            "verdict": "PASS",
            "total_bars": len(comparisons),
            "critical_divergences": 0,
            "non_critical_divergences": non_critical_count,
        }

    divergent_bars = []
    for c in critical:
        summary: dict[str, Any] = {
            "verdict": c.get("verdict"),
            "has_critical_divergence": c.get("has_critical_divergence"),
        }
        cj = c.get("comparison_json", {})
        if isinstance(cj, dict):
            summary["critical_divergence_count"] = cj.get("critical_divergence_count", 1)
            fields = cj.get("fields", {})
            divergent_fields = [
                fname for fname, fdata in fields.items()
                if isinstance(fdata, dict) and fdata.get("critical") and not fdata.get("match", True)
            ]
            if divergent_fields:
                summary["divergent_fields"] = divergent_fields
        divergent_bars.append(summary)

    return {
        "verdict": "FAIL",
        "total_bars": len(comparisons),
        "critical_divergences": len(critical),
        "non_critical_divergences": non_critical_count,
        "divergent_bars": divergent_bars,
    }


async def _query_comparisons(db_url: str, run_id: str | None, session_day: str | None) -> list[dict]:
    """Query shadow_comparisons table via asyncpg."""
    try:
        import asyncpg
    except ImportError:
        print(
            "ERROR: asyncpg is not installed. Install it with: pip install asyncpg",
            file=sys.stderr,
        )
        sys.exit(2)

    session_day_filter = date.fromisoformat(session_day) if session_day is not None else None

    conn = await asyncpg.connect(db_url)
    try:
        if run_id is None:
            # Find the most recent run_id
            row = await conn.fetchrow(
                "SELECT run_id FROM shadow_comparisons ORDER BY created_at DESC LIMIT 1"
            )
            if row is None:
                return []
            run_id = row["run_id"]

        if session_day_filter is not None:
            rows = await conn.fetch(
                """
                SELECT verdict, has_critical_divergence, comparison_json
                FROM shadow_comparisons
                WHERE run_id = $1 AND session_day = $2::date
                ORDER BY created_at
                """,
                run_id,
                session_day_filter,
            )
        else:
            rows = await conn.fetch(
                """
                SELECT verdict, has_critical_divergence, comparison_json
                FROM shadow_comparisons
                WHERE run_id = $1
                ORDER BY created_at
                """,
                run_id,
            )

        result = []
        for row in rows:
            comparison_json = row["comparison_json"]
            if isinstance(comparison_json, str):
                comparison_json = json.loads(comparison_json)
            result.append({
                "verdict": row["verdict"],
                "has_critical_divergence": row["has_critical_divergence"],
                "comparison_json": comparison_json or {},
            })
        return result
    finally:
        await conn.close()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate shadow-run parity verdict before production cutover.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scripts/parity_verdict.py --db-url postgresql://user:pass@localhost/orbcrt
  python scripts/parity_verdict.py --db-url postgresql://... --run-id abc-123
  python scripts/parity_verdict.py --db-url postgresql://... --session-day 2026-03-24 --min-bars 20
""",
    )
    parser.add_argument(
        "--db-url",
        required=True,
        help="PostgreSQL connection string (e.g. postgresql://user:pass@host/dbname)",
    )
    parser.add_argument(
        "--run-id",
        default=None,
        help="Shadow run ID to evaluate. If omitted, uses the most recent run.",
    )
    parser.add_argument(
        "--session-day",
        default=None,
        metavar="YYYY-MM-DD",
        help="Filter comparisons by session_day date.",
    )
    parser.add_argument(
        "--min-bars",
        type=int,
        default=10,
        help="Minimum number of comparison bars required to issue PASS (default: 10).",
    )

    args = parser.parse_args()

    comparisons = asyncio.run(
        _query_comparisons(args.db_url, args.run_id, args.session_day)
    )

    result = evaluate_verdict(comparisons, min_bars=args.min_bars)

    if result["verdict"] == "PASS":
        print("PARITY VERDICT: PASS")
        print(
            f"  Total bars evaluated: {result['total_bars']}"
            f"  |  Critical divergences: {result['critical_divergences']}"
            f"  |  Non-critical divergences: {result.get('non_critical_divergences', 0)}"
        )
        sys.exit(0)
    else:
        print("PARITY VERDICT: FAIL")
        print(json.dumps(result, indent=2), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
