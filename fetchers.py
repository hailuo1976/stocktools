"""Comparative data fetching for akshare and tushare.

Each public ``fetch_*`` function returns a dict with two normalized
DataFrames (``akshare`` and ``tushare`` keys) sharing a common column
schema, so the rest of the demo can treat them interchangeably.

Normalization schema
--------------------
Stock quotes (daily):
    date, open, high, low, close, volume, amount
Index daily:
    date, open, high, low, close, volume, amount
Income statement (quarterly):
    ann_date, end_date, revenue, n_income

The tushare branch is wrapped in try/except so the demo runs even when
no token is configured — it then returns ``None`` for the tushare side.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Dict, Optional

import pandas as pd

import akshare as ak

from config import (
    DEFAULT_INDEX,
    DEFAULT_STOCK,
    END_DATE,
    START_DATE,
    TUSHARE_AVAILABLE,
    TUSHARE_TOKEN,
)
from errors import (
    DataUnavailable,
    NetworkError,
    RateLimitError,
    StocktoolsError,
    TushareUnavailable,
    classify_tushare_error,
    retry_on_network,
)

log = logging.getLogger("stocktools.fetchers")

# --- lazy tushare import ---------------------------------------------------
_ts_api = None


def _get_tushare():
    """Import tushare lazily and authenticate once."""
    global _ts_api
    if not TUSHARE_AVAILABLE:
        raise TushareUnavailable(
            "TUSHARE_TOKEN not set — skipping tushare section. "
            "Get a token at https://tushare.pro"
        )
    if _ts_api is None:
        import tushare as ts  # imported lazily so the demo runs w/o tushare

        ts.set_token(TUSHARE_TOKEN)
        _ts_api = ts.pro_api()
    return _ts_api


# --- result container ------------------------------------------------------
@dataclass
class FetchResult:
    """Bundle of normalized frames + timing metadata."""

    akshare_df: Optional[pd.DataFrame]
    tushare_df: Optional[pd.DataFrame]
    akshare_seconds: float
    tushare_seconds: float
    source_used: Dict[str, bool]

    def summary(self) -> str:
        def shape(df):
            return "— (no data)" if df is None else f"{df.shape[0]} rows × {df.shape[1]} cols"

        return (
            f"  akshare : {shape(self.akshare_df):<28}  ({self.akshare_seconds:.3f}s)\n"
            f"  tushare : {shape(self.tushare_df):<28}  ({self.tushare_seconds:.3f}s)"
        )


# ==========================================================================
# 1) Stock daily quotes
# ==========================================================================
@retry_on_network()
def _ak_stock_daily(code: str, start: str, end: str) -> pd.DataFrame:
    """akshare: daily OHLCV. Try Eastmoney (qfq) first, fall back to Sina."""
    last_exc: Exception | None = None

    # Source 1: Eastmoney (forward-adjusted)
    try:
        df = ak.stock_zh_a_hist(
            symbol=code,
            period="daily",
            start_date=start,
            end_date=end,
            adjust="qfq",
        )
        if df is not None and not df.empty:
            return _normalize_ak_stock(df)
        last_exc = RuntimeError("stock_zh_a_hist returned empty")
    except Exception as exc:
        last_exc = exc
        log.info("akshare stock_zh_a_hist failed: %s", exc)

    # Source 2: Sina (unadjusted)
    try:
        df = ak.stock_zh_a_daily(symbol=f"sh{code}", start_date=start, end_date=end, adjust="qfq")
        if df is not None and not df.empty:
            return _normalize_ak_stock(df)
    except Exception as exc:
        log.info("akshare stock_zh_a_daily failed: %s", exc)

    raise NetworkError(f"akshare stock endpoints all failed: {last_exc}")


def _normalize_ak_stock(df: pd.DataFrame) -> pd.DataFrame:
    """Map Chinese column names to the common schema and sort ascending."""
    col_map = {
        "日期": "date", "date": "date",
        "开盘": "open", "open": "open",
        "最高": "high", "high": "high",
        "最低": "low", "low": "low",
        "收盘": "close", "close": "close",
        "成交量": "volume", "volume": "volume",
        "成交额": "amount", "amount": "amount",
    }
    df = df.rename(columns=col_map)
    keep = ["date", "open", "high", "low", "close", "volume", "amount"]
    df = df[[c for c in keep if c in df.columns]].copy()
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def _ts_stock_daily(code: str, start: str, end: str) -> pd.DataFrame:
    """tushare: daily OHLCV, forward-adjusted (qfq) to match akshare.

    Uses ``ts.pro_bar(adj='qfq')``. Internally pro_bar calls
    ``adj_factor`` once per invocation — the free-tier rate limit for
    ``adj_factor`` is 1 req/hour, so do not re-run this section more
    than once per hour.

    tushare wants the symbol suffixed (``600519.SH`` / ``000001.SZ``).
    """
    import tushare as ts  # lazy

    _get_tushare()  # authenticates
    ts_code = _to_ts_code(code)
    try:
        df = ts.pro_bar(
            ts_code=ts_code,
            start_date=start,
            end_date=end,
            adj="qfq",       # forward-adjusted, matches akshare adjust='qfq'
            freq="D",
        )
    except Exception as exc:
        raise classify_tushare_error(exc) from exc
    if df is None or df.empty:
        raise DataUnavailable(f"tushare pro_bar returned no rows for {ts_code}")

    df = df.rename(columns={"trade_date": "date", "vol": "volume"})
    keep = ["date", "open", "high", "low", "close", "volume", "amount"]
    df = df[[c for c in keep if c in df.columns]].copy()
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    return df.sort_values("date").reset_index(drop=True)


def fetch_stock_daily(
    code: str = DEFAULT_STOCK,
    start: str = START_DATE,
    end: str = END_DATE,
) -> FetchResult:
    """Fetch daily quotes from both providers and normalize."""
    print(f"\n[1] Stock daily quotes for {code}  ({start} → {end})")

    ak_df, ak_t = _safe_call(_ak_stock_daily, code, start, end)
    ts_df, ts_t = _safe_call(_ts_stock_daily, code, start, end)

    return FetchResult(
        akshare_df=ak_df,
        tushare_df=ts_df,
        akshare_seconds=ak_t,
        tushare_seconds=ts_t,
        source_used={"akshare": ak_df is not None, "tushare": ts_df is not None},
    )


# ==========================================================================
# 2) Index daily
# ==========================================================================
@retry_on_network()
def _ak_index_daily(code: str, start: str, end: str) -> pd.DataFrame:
    """akshare: index daily. Try Sina first, fall back to Eastmoney."""
    last_exc: Exception | None = None
    for symbol, fn_name in (
        (f"sh{code}", "stock_zh_index_daily"),       # Sina
        (f"sh{code}", "stock_zh_index_daily_em"),    # Eastmoney
    ):
        try:
            df = getattr(ak, fn_name)(symbol=symbol)
        except Exception as exc:
            last_exc = exc
            log.info("akshare %s failed: %s", fn_name, exc)
            continue
        if df is None or df.empty:
            last_exc = RuntimeError(f"{fn_name} returned empty")
            continue
        df = df.rename(columns={"date": "date"})
        keep = ["date", "open", "high", "low", "close", "volume", "amount"]
        df = df[[c for c in keep if c in df.columns]].copy()
        df["date"] = pd.to_datetime(df["date"])
        mask = (df["date"] >= pd.to_datetime(start)) & (df["date"] <= pd.to_datetime(end))
        return df.loc[mask].sort_values("date").reset_index(drop=True)
    raise NetworkError(f"akshare index endpoints all failed: {last_exc}")


def _ts_index_daily(code: str, start: str, end: str) -> pd.DataFrame:
    api = _get_tushare()
    ts_code = _to_ts_index(code)
    try:
        df = api.index_daily(ts_code=ts_code, start_date=start, end_date=end)
    except Exception as exc:
        raise classify_tushare_error(exc) from exc
    if df is None or df.empty:
        raise DataUnavailable(f"tushare returned no index rows for {ts_code}")

    df = df.rename(columns={"trade_date": "date", "vol": "volume"})
    keep = ["date", "open", "high", "low", "close", "volume", "amount"]
    df = df[[c for c in keep if c in df.columns]].copy()
    df["date"] = pd.to_datetime(df["date"], format="%Y%m%d")
    return df.sort_values("date").reset_index(drop=True)


def fetch_index_daily(
    code: str = DEFAULT_INDEX,
    start: str = START_DATE,
    end: str = END_DATE,
) -> FetchResult:
    print(f"\n[2] Index daily for sh{code}  ({start} → {end})")

    ak_df, ak_t = _safe_call(_ak_index_daily, code, start, end)
    ts_df, ts_t = _safe_call(_ts_index_daily, code, start, end)

    return FetchResult(
        akshare_df=ak_df,
        tushare_df=ts_df,
        akshare_seconds=ak_t,
        tushare_seconds=ts_t,
        source_used={"akshare": ak_df is not None, "tushare": ts_df is not None},
    )


# ==========================================================================
# 3) Income statement (quarterly)
# ==========================================================================
@retry_on_network()
def _ak_income(code: str) -> pd.DataFrame:
    try:
        df = ak.stock_financial_report_sina(
            stock=f"sh{code}", symbol="利润表"
        )
    except Exception as exc:
        raise NetworkError(f"akshare stock_financial_report_sina failed: {exc}") from exc
    if df is None or df.empty:
        raise DataUnavailable(f"akshare returned no income rows for {code}")

    # Sina reports Chinese column names; pick a stable subset.
    col_map = {
        "报告日": "ann_date",
        "营业收入": "revenue",
        "净利润": "n_income",
    }
    df = df.rename(columns=col_map)
    keep = [c for c in ("ann_date", "revenue", "n_income") if c in df.columns]
    df = df[keep].copy()
    if "ann_date" in df:
        df["ann_date"] = pd.to_datetime(df["ann_date"], errors="coerce")
    # Sina returns most-recent-first; flip to chronological.
    return df.sort_values("ann_date").reset_index(drop=True).head(8)


def _ts_income(code: str) -> pd.DataFrame:
    api = _get_tushare()
    ts_code = _to_ts_code(code)
    try:
        df = api.income(
            ts_code=ts_code,
            fields="ts_code,ann_date,f_ann_date,end_date,revenue,n_income",
        )
    except Exception as exc:
        raise classify_tushare_error(exc) from exc
    if df is None or df.empty:
        raise DataUnavailable(f"tushare returned no income rows for {ts_code}")

    keep = [c for c in ("ann_date", "end_date", "revenue", "n_income") if c in df.columns]
    df = df[keep].copy()
    if "ann_date" in df:
        df["ann_date"] = pd.to_datetime(df["ann_date"], format="%Y%m%d", errors="coerce")
    return df.sort_values("ann_date").reset_index(drop=True).head(8)


def fetch_income_statement(code: str = DEFAULT_STOCK) -> FetchResult:
    print(f"\n[3] Income statement (recent 8 periods) for {code}")

    ak_df, ak_t = _safe_call(_ak_income, code)
    ts_df, ts_t = _safe_call(_ts_income, code)

    return FetchResult(
        akshare_df=ak_df,
        tushare_df=ts_df,
        akshare_seconds=ak_t,
        tushare_seconds=ts_t,
        source_used={"akshare": ak_df is not None, "tushare": ts_df is not None},
    )


# ==========================================================================
# helpers
# ==========================================================================
def _to_ts_code(code: str) -> str:
    """600519 -> 600519.SH ; 000001 -> 000001.SZ."""
    code = code.zfill(6)
    suffix = ".SH" if code.startswith(("6", "9")) else ".SZ"
    return f"{code}{suffix}"


def _to_ts_index(code: str) -> str:
    """000001 -> 000001.SH (SSE Composite)."""
    return f"{code.zfill(6)}.SH"


def _safe_call(fn, *args, **kwargs) -> tuple[Optional[pd.DataFrame], float]:
    """Run a fetcher, return (df_or_None, elapsed_seconds).

    Errors are logged and translated to ``None`` so the demo can keep
    going on the other provider.
    """
    start = time.perf_counter()
    try:
        return fn(*args, **kwargs), time.perf_counter() - start
    except TushareUnavailable as exc:
        log.info("tushare skipped: %s", exc)
        print(f"    · tushare skipped ({exc})")
        return None, 0.0
    except (DataUnavailable, RateLimitError, NetworkError, StocktoolsError) as exc:
        log.warning("%s failed: %s", fn.__name__, exc)
        print(f"    · {fn.__name__} failed: {exc}")
        return None, time.perf_counter() - start
    except Exception as exc:
        # Last-resort net for unexpected provider exceptions
        log.exception("unexpected error in %s", fn.__name__)
        print(f"    · {fn.__name__} unexpected error: {exc}")
        return None, time.perf_counter() - start
