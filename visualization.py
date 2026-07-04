"""Data processing & visualization.

Produces three charts from a normalized ``FetchResult``:

1. ``price_<code>.png``      — close-price line, both providers overlaid
2. ``returns_<code>.png``    — histogram of daily log-returns
3. ``comparison_<code>.png`` — side-by-side bar chart of completeness

Uses a non-interactive ``Agg`` backend so the demo runs headless.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from config import OUTPUT_DIR


def _log_returns(df: pd.DataFrame) -> pd.Series:
    close = pd.to_numeric(df["close"], errors="coerce").dropna()
    return np.log(close / close.shift(1)).dropna()


def plot_price_overlay(
    ak_df: Optional[pd.DataFrame],
    ts_df: Optional[pd.DataFrame],
    code: str,
) -> Optional[Path]:
    if ak_df is None and ts_df is None:
        return None

    fig, ax = plt.subplots(figsize=(10, 5))
    if ak_df is not None:
        ax.plot(ak_df["date"], ak_df["close"], label="akshare", lw=1.6)
    if ts_df is not None:
        ax.plot(ts_df["date"], ts_df["close"], label="tushare", lw=1.2, alpha=0.85)

    ax.set_title(f"Daily close — {code}")
    ax.set_xlabel("date")
    ax.set_ylabel("price (CNY)")
    ax.grid(True, alpha=0.3)
    ax.legend()

    out = OUTPUT_DIR / f"price_{code}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def plot_returns_histogram(
    ak_df: Optional[pd.DataFrame],
    ts_df: Optional[pd.DataFrame],
    code: str,
) -> Optional[Path]:
    series = {}
    if ak_df is not None:
        series["akshare"] = _log_returns(ak_df)
    if ts_df is not None:
        series["tushare"] = _log_returns(ts_df)
    if not series:
        return None

    fig, ax = plt.subplots(figsize=(10, 5))
    bins = np.linspace(-0.06, 0.06, 41)
    for name, r in series.items():
        ax.hist(r, bins=bins, alpha=0.6, label=f"{name} (μ={r.mean():.4f}, σ={r.std():.4f})")

    ax.set_title(f"Daily log-returns distribution — {code}")
    ax.set_xlabel("log return")
    ax.set_ylabel("frequency")
    ax.grid(True, alpha=0.3)
    ax.legend()

    out = OUTPUT_DIR / f"returns_{code}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def plot_comparison_bars(
    ak_df: Optional[pd.DataFrame],
    ts_df: Optional[pd.DataFrame],
    ak_t: float,
    ts_t: float,
    code: str,
) -> Optional[Path]:
    """Side-by-side bars: rows / cols / response time (normalized 0–1).

    Each metric is min-max normalized across the two providers so the
    bars are on a comparable scale.
    """
    metrics: dict[str, list[float]] = {"rows": [], "cols": [], "response_sec": []}

    for df in (ak_df, ts_df):
        metrics["rows"].append(0 if df is None else df.shape[0])
        metrics["cols"].append(0 if df is None else df.shape[1])
    metrics["response_sec"] = [ak_t, ts_t]

    # normalize each metric to [0,1]
    norm: dict[str, list[float]] = {}
    for k, vals in metrics.items():
        lo, hi = min(vals), max(vals)
        span = hi - lo
        norm[k] = [0.5, 0.5] if span == 0 else [(v - lo) / span for v in vals]

    labels = list(metrics.keys())
    ak_vals = [norm[k][0] for k in labels]
    ts_vals = [norm[k][1] for k in labels]

    x = np.arange(len(labels))
    width = 0.35

    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(x - width / 2, ak_vals, width, label="akshare")
    ax.bar(x + width / 2, ts_vals, width, label="tushare")

    # raw-value annotations on each bar
    for i, k in enumerate(labels):
        ax.text(i - width / 2, max(ak_vals[i], 0.02), f"{metrics[k][0]:.3g}",
                ha="center", va="bottom", fontsize=8)
        ax.text(i + width / 2, max(ts_vals[i], 0.02), f"{metrics[k][1]:.3g}",
                ha="center", va="bottom", fontsize=8)

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.2)
    ax.set_ylabel("normalized (per-metric) — raw value labeled above bar")
    ax.set_title(f"Provider comparison — {code}")
    ax.grid(True, axis="y", alpha=0.3)
    ax.legend()

    out = OUTPUT_DIR / f"comparison_{code}.png"
    fig.tight_layout()
    fig.savefig(out, dpi=120)
    plt.close(fig)
    return out


def render_all(
    ak_df: Optional[pd.DataFrame],
    ts_df: Optional[pd.DataFrame],
    ak_t: float,
    ts_t: float,
    code: str,
) -> list[Path]:
    paths: list[Path] = []
    for fn in (plot_price_overlay, plot_returns_histogram):
        p = fn(ak_df, ts_df, code)
        if p:
            paths.append(p)
    p = plot_comparison_bars(ak_df, ts_df, ak_t, ts_t, code)
    if p:
        paths.append(p)
    return paths
