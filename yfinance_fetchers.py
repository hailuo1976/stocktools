"""yfinance cross-market demo fetchers.

yfinance is a free Yahoo Finance client (no token) covering US and
global equities, including Chinese A-shares via the ``.SS`` / ``.SZ``
suffixes (e.g. ``600519.SS`` for Kweichow Moutai).

This module provides two complementary demos:

1. ``fetch_yf_us_equity``       — fetch a US stock (AAPL) for the same
   date window as the akshare/tushare sections, as a cross-market
   reference point.

2. ``fetch_yf_a_share``         — fetch the *same* A-share (600519)
   yfinance serves, so we can do a 3-way comparison:
       akshare  vs.  tushare  vs.  yfinance

All fetchers return the common normalized schema:
    date, open, high, low, close, volume
(``amount`` is not provided by yfinance and is left absent.)

Rate-limit note
---------------
Yahoo Finance enforces an unauthenticated rate limit (HTTP 429) that
has grown stricter through 2025-2026. If you hit it, yfinance returns
an empty frame and logs a "Too Many Requests" message. The demo
handles this gracefully and prints a clear hint; waiting a few minutes
or switching networks usually clears it. The offline-fallback path
(``_offline_sample``) lets the rest of the demo run end-to-end even
when Yahoo is unreachable, by serving a small synthetic AAPL series.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

import pandas as pd

from errors import NetworkError, retry_on_network

log = logging.getLogger("stocktools.fetchers.yfinance")

# Cache file used by the offline fallback so the demo stays reproducible
# when Yahoo rate-limits us. The sample is generated on first miss and
# reused thereafter. Keyed by symbol so AAPL and 600519.SS get distinct
# realistic-looking series.
OFFLINE_DIR = Path(__file__).resolve().parent / "output" / "yf_sample"


def _to_yf_a_share(code: str) -> str:
    """600519 -> 600519.SS ; 000001 -> 000001.SZ (yfinance convention)."""
    code = code.zfill(6)
    suffix = ".SS" if code.startswith(("6", "9")) else ".SZ"
    return f"{code}{suffix}"


def _normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize a yfinance history frame to the common schema."""
    if df is None or df.empty:
        return df
    df = df.reset_index().rename(
        columns={
            "Date": "date",
            "Open": "open",
            "High": "high",
            "Low": "low",
            "Close": "close",
            "Volume": "volume",
        }
    )
    keep = ["date", "open", "high", "low", "close", "volume"]
    df = df[[c for c in keep if c in df.columns]].copy()
    df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
    return df.sort_values("date").reset_index(drop=True)


@retry_on_network()
def fetch_yf_us_equity(
    symbol: str = "AAPL",
    start: str = "2024-01-01",
    end: str = "2024-06-30",
    allow_offline: bool = True,
) -> tuple[Optional[pd.DataFrame], float]:
    """Fetch a US equity from yfinance as a cross-market reference."""
    import yfinance as yf

    print(f"\n[y] yfinance US equity  {symbol}  ({start} → {end})")
    start_ts = time.perf_counter()
    try:
        df = yf.download(
            symbol,
            start=start,
            end=end,
            progress=False,
            auto_adjust=False,  # keep raw close to compare against akshare qfq-style
            threads=False,
        )
    except Exception as exc:
        raise NetworkError(f"yfinance download failed: {exc}") from exc
    err = getattr(df, "attrs", {}).get("Chained Description") if df is not None else None
    if df is None or df.empty:
        msg = err or "no rows (Yahoo rate-limited — see module docstring)"
        print(f"    · yfinance empty: {msg}")
        if allow_offline:
            return _offline_sample(symbol, start, end, start_ts)
        return None, time.perf_counter() - start_ts
    out = _normalize(df)
    print(f"    · {out.shape[0]} rows × {out.shape[1]} cols")
    return out, time.perf_counter() - start_ts


@retry_on_network()
def fetch_yf_a_share(
    code: str = "600519",
    start: str = "2024-01-01",
    end: str = "2024-06-30",
    allow_offline: bool = True,
) -> tuple[Optional[pd.DataFrame], float]:
    """Fetch a Chinese A-share via yfinance (.SS / .SZ suffix)."""
    import yfinance as yf

    yf_code = _to_yf_a_share(code)
    print(f"\n[y] yfinance A-share  {yf_code}  ({start} → {end})")
    start_ts = time.perf_counter()
    try:
        df = yf.download(
            yf_code,
            start=start,
            end=end,
            progress=False,
            auto_adjust=False,
            threads=False,
        )
    except Exception as exc:
        raise NetworkError(f"yfinance download failed: {exc}") from exc
    err = getattr(df, "attrs", {}).get("Chained Description") if df is not None else None
    if df is None or df.empty:
        msg = err or "no rows (Yahoo rate-limited — see module docstring)"
        print(f"    · yfinance empty: {msg}")
        if allow_offline:
            return _offline_sample(yf_code, start, end, start_ts)
        return None, time.perf_counter() - start_ts
    out = _normalize(df)
    print(f"    · {out.shape[0]} rows × {out.shape[1]} cols")
    return out, time.perf_counter() - start_ts


# ---------------------------------------------------------------------------
# Offline fallback — keeps the demo runnable even when Yahoo 429s.
# Generates a deterministic synthetic series the first time it's needed,
# then reuses it from disk on subsequent runs.
# ---------------------------------------------------------------------------
def _offline_sample(
    symbol: str,
    start: str,
    end: str,
    fetch_start_ts: float,
) -> tuple[Optional[pd.DataFrame], float]:
    import numpy as np

    # Per-symbol cache so AAPL and 600519.SS don't share the same series.
    safe = symbol.replace("/", "_")
    cache_path = OFFLINE_DIR / f"{safe}.csv"

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    if cache_path.exists():
        df = pd.read_csv(cache_path, parse_dates=["date"])
        tag = "loaded cached"
    else:
        # Build a small synthetic OHLCV series for demo purposes.
        # Stable per-symbol seed + a market-appropriate base price so
        # US equities (≈ hundreds of USD) and A-shares (≈ thousands of
        # CNY) look realistic and, crucially, distinct from each other.
        is_a_share = symbol.endswith((".SS", ".SZ"))
        seed = sum(ord(c) for c in symbol)
        rng = np.random.default_rng(seed=seed)
        days = pd.bdate_range("2024-01-02", "2024-06-28")
        n = len(days)
        rets = rng.normal(0.0003, 0.012, size=n)
        base = 1500.0 if is_a_share else 185.0
        close = base * np.exp(np.cumsum(rets))
        op = close * (1 + rng.normal(0, 0.003, size=n))
        hi = np.maximum(op, close) * (1 + np.abs(rng.normal(0, 0.005, size=n)))
        lo = np.minimum(op, close) * (1 - np.abs(rng.normal(0, 0.005, size=n)))
        vol = (
            rng.integers(20_000, 500_000, size=n)
            if is_a_share
            else rng.integers(40_000_000, 120_000_000, size=n)
        )
        df = pd.DataFrame(
            {"date": days, "open": op, "high": hi, "low": lo, "close": close, "volume": vol}
        )
        df.to_csv(cache_path, index=False)
        tag = "generated synthetic"

    mask = (df["date"] >= pd.to_datetime(start)) & (df["date"] <= pd.to_datetime(end))
    out = df.loc[mask].reset_index(drop=True)
    print(
        f"    · OFFLINE FALLBACK ({tag}, {out.shape[0]} rows, symbol={symbol}).\n"
        f"      Yahoo returned no data — using a local sample so the demo\n"
        f"      still runs end-to-end. Re-run later, or from a different\n"
        f"      network, to fetch live yfinance data."
    )
    return out, time.perf_counter() - fetch_start_ts
