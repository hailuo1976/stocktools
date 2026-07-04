"""Demonstration entry point.

Runs every section with explanatory text and sample output:

    0. configuration summary
    1. fetch_stock_daily     — comparative OHLCV
    2. fetch_index_daily     — comparative index
    3. fetch_income_statement — comparative fundamentals
    4. visualization         — three PNGs in output/
    5. performance metrics   — completeness / agreement tables
    6. error handling        — bad ticker, simulated rate-limit
    7. yfinance              — US equity + A-share via .SS
    8. three-way comparison  — akshare vs tushare vs yfinance

Usage
-----
    python3 main.py                # run all sections
    python3 main.py --list         # list sections
    python3 main.py 1 2 7          # run only sections 1, 2 and 7
    python3 main.py yfinance       # run by name (supports prefixes)
    python3 main.py stock index    # multiple by name

Run with: ``python3 main.py``
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import akshare as ak
from tabulate import tabulate

import config
from errors import (
    DataUnavailable,
    NetworkError,
    RateLimitError,
    StocktoolsError,
    retry_on_network,
)
from fetchers import (
    FetchResult,
    fetch_index_daily,
    fetch_income_statement,
    fetch_stock_daily,
    _safe_call,
    _ak_stock_daily,
)
from performance import print_performance_table
from visualization import render_all
from yfinance_fetchers import fetch_yf_a_share, fetch_yf_us_equity


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )


# =========================================================================
# Section 0 — environment summary
# =========================================================================
def section_0_env() -> None:
    config.banner("0 · Environment & configuration")
    rows = [
        ["python", "see sys.version"],
        ["akshare", ak.__version__],
        ["tushare", "installed" if _tushare_installed() else "not installed"],
        ["TUSHARE_TOKEN", "set" if config.TUSHARE_AVAILABLE else "NOT set (tushare sections will be skipped)"],
        ["default stock", config.DEFAULT_STOCK + " (Kweichow Moutai)"],
        ["default index", "sh" + config.DEFAULT_INDEX + " (SSE Composite)"],
        ["date range", f"{config.START_DATE} → {config.END_DATE}"],
        ["output dir", str(config.OUTPUT_DIR)],
    ]
    print(tabulate(rows, headers=["item", "value"], tablefmt="github"))


def _tushare_installed() -> bool:
    try:
        import tushare  # noqa: F401

        return True
    except ImportError:
        return False


# =========================================================================
# Section 1 — stock daily quotes
# =========================================================================
def section_1_stock() -> FetchResult:
    config.banner("1 · Stock daily quotes — akshare vs tushare")
    print(
        "Both providers expose daily OHLCV for A-share stocks. akshare wraps\n"
        "Eastmoney's web endpoint; tushare serves cleaned data via token-gated\n"
        "API. We normalize both to: date open high low close volume amount."
    )
    res = fetch_stock_daily()
    print(res.summary())
    print("\n  akshare head:")
    print(_preview(res.akshare_df))
    print("\n  tushare head:")
    print(_preview(res.tushare_df))
    return res


# =========================================================================
# Section 2 — index daily
# =========================================================================
def section_2_index() -> FetchResult:
    config.banner("2 · Index daily — SSE Composite")
    print(
        "Index endpoints round-trip the same way. Useful for cross-checking\n"
        "that any divergence in section 1 isn't provider-side noise."
    )
    res = fetch_index_daily()
    print(res.summary())
    print("\n  akshare head:")
    print(_preview(res.akshare_df))
    print("\n  tushare head:")
    print(_preview(res.tushare_df))
    return res


# =========================================================================
# Section 3 — income statement
# =========================================================================
def section_3_income() -> FetchResult:
    config.banner("3 · Income statement — quarterly fundamentals")
    print(
        "akshare pulls Sina's 利润表; tushare uses its income endpoint.\n"
        "Field vocabularies differ; we project both onto ann_date / revenue / n_income."
    )
    res = fetch_income_statement()
    print(res.summary())
    print("\n  akshare head:")
    print(_preview(res.akshare_df))
    print("\n  tushare head:")
    print(_preview(res.tushare_df))
    return res


# =========================================================================
# Section 4 — visualization
# =========================================================================
def section_4_viz(stock_res: FetchResult) -> None:
    config.banner("4 · Visualization — charts saved to output/")
    paths = render_all(
        stock_res.akshare_df,
        stock_res.tushare_df,
        stock_res.akshare_seconds,
        stock_res.tushare_seconds,
        code=config.DEFAULT_STOCK,
    )
    print("Generated:")
    for p in paths:
        print(f"  · {p.relative_to(config.PROJECT_ROOT)}")


# =========================================================================
# Section 5 — performance metrics
# =========================================================================
def section_5_perf(
    stock_res: FetchResult,
    index_res: FetchResult,
    income_res: FetchResult,
) -> None:
    config.banner("5 · Performance & completeness metrics")
    print_performance_table(
        "Stock daily quotes",
        stock_res.akshare_df, stock_res.tushare_df,
        stock_res.akshare_seconds, stock_res.tushare_seconds,
    )
    print_performance_table(
        "Index daily",
        index_res.akshare_df, index_res.tushare_df,
        index_res.akshare_seconds, index_res.tushare_seconds,
    )
    print_performance_table(
        "Income statement",
        income_res.akshare_df, income_res.tushare_df,
        income_res.akshare_seconds, income_res.tushare_seconds,
    )


# =========================================================================
# Section 6 — error handling
# =========================================================================
def section_6_errors() -> None:
    config.banner("6 · Error handling — bad ticker & simulated rate-limit")
    print(
        "Three failure modes are handled gracefully:\n"
        "  a) invalid ticker → DataUnavailable (logged, returns None)\n"
        "  b) simulated rate-limit → retry-on-network backs off and retries\n"
        "  c) missing tushare token → TushareUnavailable (logged, skipped)"
    )

    print("\n  (a) bad ticker:")
    df, t = _safe_call(_ak_stock_daily, "000BAD", config.START_DATE, config.END_DATE)
    print(f"      result = {df!r}   elapsed = {t:.3f}s")

    print("\n  (b) simulated rate-limit & retry:")
    _demo_retry()

    print("\n  (c) explicit exception classes (for reference):")
    for cls in (DataUnavailable, NetworkError, RateLimitError, StocktoolsError):
        print(f"      · {cls.__name__}")


@retry_on_network(max_attempts=3, base_delay=0.3, backoff_factor=2.0, jitter=0.1)
def _demo_retry() -> None:
    """A flaky function: raises twice, then succeeds on the 3rd attempt."""
    _demo_retry.calls = getattr(_demo_retry, "calls", 0) + 1
    calls = _demo_retry.calls
    if calls < 3:
        print(f"      attempt {calls}: raising RateLimitError")
        raise RateLimitError(f"simulated 429 (attempt {calls})")
    print(f"      attempt {calls}: success")


# =========================================================================
# helpers
# =========================================================================
def _preview(df, n: int = 5) -> str:
    if df is None:
        return "    —"
    return df.head(n).to_string(index=False)


def main() -> None:
    args = _parse_args()
    configure_logging()
    requested = args.sections

    if not requested or "all" in requested:
        requested = list(SECTIONS.keys())

    # Always show environment summary first, unless explicitly listed.
    if "0" not in requested and "env" not in requested and "all" not in args.sections:
        section_0_env()

    state: dict = {}
    for key in requested:
        if key == "0" or key == "env":
            section_0_env()
        elif key in ("1", "stock"):
            state["stock"] = section_1_stock()
        elif key in ("2", "index"):
            section_2_index()
        elif key in ("3", "income"):
            section_3_income()
        elif key in ("4", "viz", "visualization"):
            stock_res = state.get("stock") or section_1_stock()
            state["stock"] = stock_res
            section_4_viz(stock_res)
        elif key in ("5", "perf", "performance"):
            stock_res = state.get("stock") or section_1_stock()
            index_res = state.get("index") or section_2_index()
            income_res = state.get("income") or section_3_income()
            section_5_perf(stock_res, index_res, income_res)
        elif key in ("6", "errors"):
            section_6_errors()
        elif key in ("7", "yfinance", "yf"):
            state["yf_us"], state["yf_a"], state["yf_us_t"], state["yf_a_t"] = section_7_yfinance()
        elif key in ("8", "compare", "comparison", "threeway"):
            stock_res = state.get("stock") or section_1_stock()
            yf_data = state.get("yf_a")
            if yf_data is None:
                _, state["yf_a"], _, state["yf_a_t"] = section_7_yfinance()
            section_8_three_way(stock_res, state["yf_a"], state.get("yf_us"), state["yf_a_t"])
        else:
            print(f"  unknown section: {key}")
            sys.exit(2)

    config.banner("demo complete")
    print(f"Charts and reports are in: {config.OUTPUT_DIR}")


SECTIONS = {
    "0":         "env / configuration summary",
    "1":         "stock daily quotes (akshare vs tushare)",
    "2":         "index daily (SSE Composite)",
    "3":         "income statement (quarterly)",
    "4":         "visualization (price/returns/comparison charts)",
    "5":         "performance & completeness metrics",
    "6":         "error handling (bad ticker / rate-limit / retry)",
    "7":         "yfinance (US equity + A-share via .SS)",
    "8":         "three-way A-share comparison",
}
_ALIASES = {
    "env": "0", "stock": "1", "index": "2", "income": "3",
    "viz": "4", "visualization": "4", "perf": "5", "performance": "5",
    "errors": "6", "yfinance": "7", "yf": "7",
    "compare": "8", "comparison": "8", "threeway": "8",
}


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="akshare × tushare × yfinance comparison demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Sections can be selected by number or name (prefix match).\n"
               "Examples:\n"
               "  python3 main.py                  # run everything\n"
               "  python3 main.py --list           # list sections\n"
               "  python3 main.py 1 7              # stock + yfinance only\n"
               "  python3 main.py yfinance compare # by name\n",
    )
    p.add_argument(
        "sections",
        nargs="*",
        help="section numbers (0-8) or names (env/stock/index/income/viz/perf/errors/yfinance/compare)",
    )
    p.add_argument(
        "--list",
        action="store_true",
        help="list all sections and exit",
    )
    args = p.parse_args()

    if args.list:
        print("Available sections:")
        for k, v in SECTIONS.items():
            print(f"  {k}: {v}")
        sys.exit(0)

    resolved: list[str] = []
    for tok in args.sections:
        if tok in SECTIONS:
            resolved.append(tok)
        elif tok in _ALIASES:
            resolved.append(_ALIASES[tok])
        elif tok.lower() == "all":
            resolved.append("all")
        else:
            # try unique prefix match on names
            matches = [v for k, v in _ALIASES.items() if k.startswith(tok.lower())]
            if len(matches) == 1:
                resolved.append(matches[0])
            else:
                p.error(f"unknown section: {tok} (try --list)")
    args.sections = resolved
    return args


# =========================================================================
# Section 7 — yfinance cross-market demo
# =========================================================================
def section_7_yfinance():
    config.banner("7 · yfinance — cross-market (US equity + A-share via .SS)")
    print(
        "yfinance is a free, no-token client for Yahoo Finance. We fetch:\n"
        "  · AAPL        — US equity, as a market-context reference\n"
        "  · 600519.SS   — the same Kweichow Moutai we pulled via akshare/tushare,\n"
        "                  to enable a 3-way comparison (next section).\n"
        "yfinance returns auto-adjusted OHLCV by default; we pass\n"
        "auto_adjust=False to keep the conventions explicit."
    )

    yf_us_df, yf_us_t = fetch_yf_us_equity(
        symbol="AAPL",
        start=f"{config.START_DATE[:4]}-{config.START_DATE[4:6]}-{config.START_DATE[6:]}",
        end=f"{config.END_DATE[:4]}-{config.END_DATE[4:6]}-{config.END_DATE[6:]}",
    )
    print("\n  AAPL head:")
    print(_preview(yf_us_df))

    yf_a_df, yf_a_t = fetch_yf_a_share(
        code=config.DEFAULT_STOCK,
        start=f"{config.START_DATE[:4]}-{config.START_DATE[4:6]}-{config.START_DATE[6:]}",
        end=f"{config.END_DATE[:4]}-{config.END_DATE[4:6]}-{config.END_DATE[6:]}",
    )
    print("\n  600519.SS head:")
    print(_preview(yf_a_df))

    return yf_us_df, yf_a_df, yf_us_t, yf_a_t


# =========================================================================
# Section 8 — three-way A-share comparison
# =========================================================================
def section_8_three_way(
    stock_res: FetchResult,
    yf_a_df,
    yf_us_df,
    yf_a_t: float,
) -> None:
    config.banner("8 · Three-way A-share comparison — akshare vs tushare vs yfinance")
    import pandas as pd

    frames = []
    if stock_res.akshare_df is not None:
        frames.append(("akshare", stock_res.akshare_df))
    if stock_res.tushare_df is not None:
        frames.append(("tushare", stock_res.tushare_df))
    if yf_a_df is not None:
        frames.append(("yfinance", yf_a_df))

    if len(frames) < 2:
        print("  Not enough sources have data to compare (rate-limit likely).")
        return

    print(
        f"  Comparing close prices for {config.DEFAULT_STOCK} on overlapping dates.\n"
        "  Note: yfinance auto-adjusted vs. akshare/tushare qfq may differ by\n"
        "  a constant scale factor depending on dividend timing."
    )

    # Build a date → close pivot for the available sources.
    pivot = pd.DataFrame()
    for name, df in frames:
        s = df[["date", "close"]].rename(columns={"close": name}).set_index("date")
        pivot = pivot.join(s, how="outer")
    pivot = pivot.dropna().sort_index()
    print(f"\n  Overlapping trading days: {len(pivot)}")
    print(pivot.head(3).to_string())

    # Pairwise mean abs % diffs
    print("\n  Pairwise mean abs % diff of close (overlapping dates):")
    cols = pivot.columns.tolist()
    for i, a in enumerate(cols):
        for b in cols[i + 1 :]:
            diff = ((pivot[a] - pivot[b]).abs() / pivot[b]) * 100
            print(f"    {a:<10} vs. {b:<10}: mean={diff.mean():.4f}%  max={diff.max():.4f}%")


if __name__ == "__main__":
    main()
