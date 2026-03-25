"""Shadow replay script.

Reads market_bars from the DB for a given session_day and replays each bar
to both the production engine and shadow engine. Compares the routing results
using the shadow comparator and persists ShadowComparison records.

Usage:
    python scripts/replay_shadow.py \\
        --db-url postgresql://user:pass@localhost/dbname \\
        --session-day 2026-03-24 \\
        --prod-engine-url http://localhost:8002 \\
        --shadow-engine-url http://localhost:8012

Requirements:
    asyncpg, httpx
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import asyncpg
import httpx


# Allow importing from services/engine/app when running from project root
WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENGINE_PATH = os.path.join(WORKSPACE_ROOT, "services", "engine")
if os.path.abspath(ENGINE_PATH) not in sys.path:
    sys.path.insert(0, os.path.abspath(ENGINE_PATH))

from app.shadow_comparator import compare_bar_results, ShadowComparisonResult


async def replay_session(
    db_url: str,
    session_day: date,
    prod_engine_url: str,
    shadow_engine_url: str,
) -> None:
    """Replay all bars for a session_day to both engines and record comparisons.

    Args:
        db_url: PostgreSQL connection URL (asyncpg format: postgresql://...).
        session_day: The trading session date to replay.
        prod_engine_url: Base URL for the production engine (e.g. http://localhost:8002).
        shadow_engine_url: Base URL for the shadow engine (e.g. http://localhost:8012).
    """
    run_id = str(uuid4())
    print(f"Run ID: {run_id}")
    print(f"Replaying session: {session_day}")
    print(f"Production engine: {prod_engine_url}")
    print(f"Shadow engine: {shadow_engine_url}")

    conn = await asyncpg.connect(db_url)
    try:
        rows = await conn.fetch(
            """
            SELECT id, instrument, ts, open, high, low, close, vwap, major_news
            FROM market_bars
            WHERE DATE(ts AT TIME ZONE 'America/Chicago') = $1
            ORDER BY ts ASC
            """,
            session_day,
        )

        total = len(rows)
        print(f"Found {total} bars for {session_day}")

        if total == 0:
            print("No bars found. Exiting.")
            return

        matches = 0
        divergences = 0

        async with httpx.AsyncClient(timeout=30.0) as client:
            for row in rows:
                bar_payload = {
                    "raw_bar_id": row["id"],
                    "instrument": row["instrument"],
                    "ts": row["ts"].isoformat(),
                    "open": str(row["open"]),
                    "high": str(row["high"]),
                    "low": str(row["low"]),
                    "close": str(row["close"]),
                    "vwap": str(row["vwap"]),
                    "major_news": row["major_news"],
                }

                # POST to production engine
                prod_resp = await client.post(
                    f"{prod_engine_url}/ingest",
                    json=bar_payload,
                )
                prod_resp.raise_for_status()

                # POST to shadow engine
                shadow_resp = await client.post(
                    f"{shadow_engine_url}/ingest",
                    json=bar_payload,
                )
                shadow_resp.raise_for_status()

                # Fetch full routing result from /ingest/last on both engines
                prod_last = await client.get(f"{prod_engine_url}/ingest/last")
                prod_last.raise_for_status()
                prod_result = prod_last.json().get("last_bar") or {}

                shadow_last = await client.get(f"{shadow_engine_url}/ingest/last")
                shadow_last.raise_for_status()
                shadow_result = shadow_last.json().get("last_bar") or {}

                # Compare results
                comparison = compare_bar_results(
                    raw_bar_id=row["id"],
                    session_day=session_day,
                    run_id=run_id,
                    prod=prod_result,
                    shadow=shadow_result,
                )

                # Persist to shadow_comparisons table
                await conn.execute(
                    """
                    INSERT INTO shadow_comparisons
                        (raw_bar_id, run_id, verdict, has_critical_divergence,
                         comparison_json, session_day, created_at)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    ON CONFLICT (raw_bar_id, run_id) DO NOTHING
                    """,
                    comparison.raw_bar_id,
                    comparison.run_id,
                    comparison.verdict,
                    comparison.has_critical_divergence,
                    json.dumps(comparison.comparison_json),
                    comparison.session_day,
                    datetime.now(tz=timezone.utc),
                )

                if comparison.verdict == "MATCH":
                    matches += 1
                else:
                    divergences += 1
                    if comparison.has_critical_divergence:
                        critical_fields = [d.field for d in comparison.critical_divergences]
                        print(
                            f"  DIVERGE (critical) bar_id={row['id']}: "
                            f"fields={critical_fields}"
                        )

        print("\n--- Summary ---")
        print(f"Run ID:      {run_id}")
        print(f"Session day: {session_day}")
        print(f"Total bars:  {total}")
        print(f"Matches:     {matches}")
        print(f"Divergences: {divergences}")

    finally:
        await conn.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay market bars to production and shadow engines and compare results."
    )
    parser.add_argument(
        "--db-url",
        required=True,
        help="PostgreSQL connection URL (asyncpg format): postgresql://user:pass@host/db",
    )
    parser.add_argument(
        "--session-day",
        required=True,
        help="Session date to replay (YYYY-MM-DD format)",
    )
    parser.add_argument(
        "--prod-engine-url",
        default="http://localhost:8002",
        help="Production engine base URL (default: http://localhost:8002)",
    )
    parser.add_argument(
        "--shadow-engine-url",
        default="http://localhost:8012",
        help="Shadow engine base URL (default: http://localhost:8012)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    session_day = date.fromisoformat(args.session_day)
    asyncio.run(
        replay_session(
            db_url=args.db_url,
            session_day=session_day,
            prod_engine_url=args.prod_engine_url,
            shadow_engine_url=args.shadow_engine_url,
        )
    )
