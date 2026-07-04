"""Performance comparison metrics.

For a pair of normalized DataFrames from ``fetchers``, produce:

* response time              (seconds, already measured by the fetcher)
* data completeness          (row count, column count, NaN ratio)
* update frequency / lag     (most-recent date vs. today)
* close-price agreement      (mean abs % diff on overlapping dates)

All metrics return plain Python primitives so they print cleanly with
``tabulate``.
"""
from __future__ import annotations

from datetime import datetime
from typing import Optional

import pandas as pd

from tabulate import tabulate


def completeness_report(name: str, df: Optional[pd.DataFrame]) -> dict:
    """Compute per-frame completeness metrics."""
    if df is None or df.empty:
        return {
            "source": name,
            "rows": 0,
            "cols": 0,
            "nan_ratio": float("nan"),
            "latest_date": None,
            "lag_days": None,
        }
    numeric = df.select_dtypes(include="number")
    nan_ratio = float(numeric.isna().mean().mean()) if not numeric.empty else 0.0
    latest = None
    lag = None
    if "date" in df.columns:
        latest = pd.to_datetime(df["date"]).max()
        lag = (datetime.now() - latest.to_pydatetime()).days
    return {
        "source": name,
        "rows": int(df.shape[0]),
        "cols": int(df.shape[1]),
        "nan_ratio": round(nan_ratio, 4),
        "latest_date": str(latest.date()) if latest else None,
        "lag_days": lag,
    }


def close_price_agreement(ak_df, ts_df) -> Optional[dict]:
    """Compare close prices on overlapping dates.

    akshare returns forward-adjusted closes by default here; tushare daily
    returns unadjusted. We report the mean absolute % difference — small
    values mean the two providers agree; large values usually indicate an
    adjustment-mismatch (not an error).
    """
    if ak_df is None or ts_df is None:
        return None
    if "close" not in ak_df.columns or "close" not in ts_df.columns:
        return None
    a = ak_df[["date", "close"]].rename(columns={"close": "ak_close"})
    b = ts_df[["date", "close"]].rename(columns={"close": "ts_close"})
    merged = pd.merge(a, b, on="date", how="inner")
    if merged.empty:
        return None
    merged["abs_pct_diff"] = (
        (merged["ak_close"] - merged["ts_close"]).abs()
        / merged["ts_close"].replace(0, pd.NA)
    ) * 100
    return {
        "overlap_dates": int(merged.shape[0]),
        "mean_abs_pct_diff": round(float(merged["abs_pct_diff"].mean()), 4),
        "max_abs_pct_diff": round(float(merged["abs_pct_diff"].max()), 4),
    }


def print_performance_table(title: str, ak_df, ts_df, ak_t: float, ts_t: float) -> None:
    """Pretty-print the performance+completeness comparison."""
    print(f"\n── {title} ──")

    rows = [
        completeness_report("akshare", ak_df),
        completeness_report("tushare", ts_df),
    ]
    # append timing
    rows[0]["response_sec"] = round(ak_t, 4)
    rows[1]["response_sec"] = round(ts_t, 4)

    headers = ["source", "rows", "cols", "nan_ratio", "latest_date", "lag_days", "response_sec"]
    table = [[r[h] for h in headers] for r in rows]
    print(tabulate(table, headers=headers, tablefmt="github"))

    agree = close_price_agreement(ak_df, ts_df)
    if agree:
        print("\n  close-price agreement on overlapping dates:")
        print(
            f"    overlap dates       : {agree['overlap_dates']}\n"
            f"    mean abs % diff     : {agree['mean_abs_pct_diff']}%\n"
            f"    max  abs % diff     : {agree['max_abs_pct_diff']}%"
        )
        if agree["mean_abs_pct_diff"] > 1.0:
            print(
                "    note: large diff — likely an adjustment mismatch "
                "(akshare qfq vs. tushare unadjusted)."
            )
    elif ak_df is None or ts_df is None:
        print("  close-price agreement: skipped (one side missing)")
    else:
        print("  close-price agreement: no overlapping dates")
