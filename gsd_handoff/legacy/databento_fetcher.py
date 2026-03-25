#!/usr/bin/env python3
"""
databento_fetcher.py
--------------------
Fetch MES1! 1-minute OHLCV bars from Databento and save to CSV.

Requirements (install before first use):
    pip install databento python-dotenv pandas

.env setup:
    Add this line to the project .env file:
        DATABENTO_API_KEY=your_key_here

Usage:
    python databento_fetcher.py --start 2025-01-02 --end 2025-01-31

Output:
    data/1min_bars/MES1_1min_YYYY-MM-DD_to_YYYY-MM-DD.csv
    Columns: timestamp, open, high, low, close, volume

Notes:
    - Dataset:  GLBX.MDP3  (CME Globex)
    - Symbol:   MES.c.0    (MES continuous front-month, adjusted)
    - Schema:   ohlcv-1m   (1-minute OHLCV)
    - Timestamps are UTC; convert to America/Chicago as needed downstream.
    - Prices are returned in USD (Databento fixed-point is normalised automatically).
    - Databento end parameter is exclusive — this script adds 1 day so --end is inclusive.
    - This script is read-only with respect to csv_replays/ and all pipeline files.
"""

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

# ── Dependency checks ──────────────────────────────────────────────────────────
try:
    from dotenv import load_dotenv
except ImportError:
    print("ERROR: python-dotenv not installed.  Run: pip install python-dotenv")
    sys.exit(1)

try:
    import databento as db
except ImportError:
    print("ERROR: databento package not installed.  Run: pip install databento")
    sys.exit(1)

try:
    import pandas as pd
except ImportError:
    print("ERROR: pandas not installed.  Run: pip install pandas")
    sys.exit(1)

# ── Constants ──────────────────────────────────────────────────────────────────
DATASET      = "GLBX.MDP3"
SYMBOL       = "MES.c.0"
STYPE_IN     = "continuous"
SCHEMA       = "ohlcv-1m"
# Databento fixed-point scale: prices stored as int * 1e-9
PRICE_SCALE  = 1_000_000_000
# Threshold above which raw fixed-point scaling is applied
PRICE_RAW_THRESHOLD = 100_000


def parse_args():
    parser = argparse.ArgumentParser(
        description="Fetch MES1! 1-min OHLCV bars from Databento and save to CSV."
    )
    parser.add_argument(
        "--start",
        required=True,
        metavar="YYYY-MM-DD",
        help="Start date (inclusive)"
    )
    parser.add_argument(
        "--end",
        required=True,
        metavar="YYYY-MM-DD",
        help="End date (inclusive)"
    )
    return parser.parse_args()


def validate_dates(start_str: str, end_str: str):
    """Parse and validate date strings.  Returns (start_dt, end_dt) as datetime."""
    fmt = "%Y-%m-%d"
    try:
        start_dt = datetime.strptime(start_str, fmt)
    except ValueError:
        print(f"ERROR: Invalid --start date '{start_str}'. Expected format: YYYY-MM-DD")
        sys.exit(1)
    try:
        end_dt = datetime.strptime(end_str, fmt)
    except ValueError:
        print(f"ERROR: Invalid --end date '{end_str}'. Expected format: YYYY-MM-DD")
        sys.exit(1)
    if end_dt < start_dt:
        print(f"ERROR: --end ({end_str}) must be >= --start ({start_str})")
        sys.exit(1)
    return start_dt, end_dt


def load_api_key(env_path: Path) -> str:
    """Load DATABENTO_API_KEY from .env.  Exits with clear message if missing."""
    load_dotenv(dotenv_path=env_path, override=False)
    api_key = os.getenv("DATABENTO_API_KEY", "").strip()
    if not api_key:
        print("ERROR: DATABENTO_API_KEY not set.")
        print(f"  .env location : {env_path}")
        print("  Fix           : Add this line to .env →  DATABENTO_API_KEY=your_key_here")
        print("  Get a key at  : https://databento.com/signup")
        sys.exit(1)
    return api_key


def normalise_prices(df: pd.DataFrame) -> pd.DataFrame:
    """
    Databento returns prices as fixed-point integers (scaled by 1e9) in some
    library versions.  Detect and normalise if needed.
    """
    price_cols = ["open", "high", "low", "close"]
    for col in price_cols:
        if col not in df.columns:
            continue
        series = df[col].dropna()
        if series.empty:
            continue
        # If median absolute value is above threshold, assume raw fixed-point
        if abs(series.median()) > PRICE_RAW_THRESHOLD:
            df[col] = df[col] / PRICE_SCALE
    return df


def fetch_bars(api_key: str, start_str: str, end_str: str) -> pd.DataFrame:
    """
    Call Databento Historical API and return a normalised DataFrame.
    Databento end is exclusive → we add 1 day to make --end inclusive.
    """
    end_exclusive = (
        datetime.strptime(end_str, "%Y-%m-%d") + timedelta(days=1)
    ).strftime("%Y-%m-%d")

    print(f"  Dataset  : {DATASET}")
    print(f"  Symbol   : {SYMBOL}  ({STYPE_IN})")
    print(f"  Schema   : {SCHEMA}")
    print(f"  Window   : {start_str}  →  {end_str}  (inclusive)")
    print()

    client = db.Historical(api_key)

    data = client.timeseries.get_range(
        dataset=DATASET,
        schema=SCHEMA,
        symbols=[SYMBOL],
        stype_in=STYPE_IN,
        start=start_str,
        end=end_exclusive,
    )

    df = data.to_df()

    # ts_event is typically the index after to_df()
    if df.index.name == "ts_event":
        df = df.reset_index()
    elif "ts_event" in df.columns:
        pass  # already a column
    else:
        # Fallback: use whatever the first column is as timestamp
        df = df.reset_index()

    return df


def build_output_df(df: pd.DataFrame) -> pd.DataFrame:
    """
    Select and order required columns: timestamp, open, high, low, close, volume.
    Rename ts_event → timestamp if needed.
    """
    # Rename timestamp column
    if "ts_event" in df.columns:
        df = df.rename(columns={"ts_event": "timestamp"})

    df = normalise_prices(df)

    required = ["timestamp", "open", "high", "low", "close", "volume"]
    available = [c for c in required if c in df.columns]
    missing   = [c for c in required if c not in df.columns]

    if missing:
        print(f"WARNING: Expected columns not found in API response: {missing}")
        print(f"         Available columns: {list(df.columns)}")

    return df[available].copy()


def main():
    args = parse_args()
    start_dt, end_dt = validate_dates(args.start, args.end)

    script_dir = Path(__file__).resolve().parent
    env_path   = script_dir / ".env"
    output_dir = script_dir / "data" / "1min_bars"

    print("=" * 60)
    print("  databento_fetcher.py  —  MES1! 1-min OHLCV")
    print("=" * 60)
    print()

    # ── API key ────────────────────────────────────────────────
    api_key = load_api_key(env_path)
    print(f"  API key loaded from : {env_path}")
    print()

    # ── Fetch ──────────────────────────────────────────────────
    print("Fetching bars …")
    raw_df = fetch_bars(api_key, args.start, args.end)

    if raw_df.empty:
        print("WARNING: API returned 0 rows for the requested window.")
        print("  Check that the date range falls within a trading period.")
        sys.exit(0)

    # ── Build output ───────────────────────────────────────────
    out_df = build_output_df(raw_df)

    # ── Output directory ───────────────────────────────────────
    output_dir.mkdir(parents=True, exist_ok=True)

    filename    = f"MES1_1min_{args.start}_to_{args.end}.csv"
    output_path = output_dir / filename

    out_df.to_csv(output_path, index=False)

    # ── Confirmation ───────────────────────────────────────────
    print("=" * 60)
    print("  FETCH COMPLETE")
    print("=" * 60)
    print(f"  Rows fetched : {len(out_df):,}")
    print(f"  Columns      : {', '.join(out_df.columns.tolist())}")
    if not out_df.empty:
        print(f"  First bar    : {out_df['timestamp'].iloc[0]}")
        print(f"  Last bar     : {out_df['timestamp'].iloc[-1]}")
    print(f"  File saved   : {output_path}")
    print()


if __name__ == "__main__":
    main()
