# stocktools — akshare × tushare × yfinance comparison demo

> **GitHub**: <https://github.com/hailuo1976/stocktools>

A self-contained Python toolkit that fetches the **same financial
indicators** from three popular data libraries — **akshare**,
**tushare**, and **yfinance** — and compares them side-by-side on
response time, data completeness, close-price agreement, and update
frequency. Designed for Chinese A-share markets with a cross-market
US-equity reference (AAPL).

## 1. Environment setup

```bash
# Python 3.9+ required (tested on 3.14)
python3 -m venv venv
source venv/bin/activate

pip install -r requirements.txt
```

### API authentication

| Library   | Auth      | How to get it |
|-----------|-----------|---------------|
| akshare   | **none**  | Public endpoints (Eastmoney / Sina wrappers); `pip install akshare` and use |
| tushare   | **token** | Register at <https://tushare.pro>, copy your token from the user page |
| yfinance  | **none**  | Public Yahoo Finance client; works without a key (subject to rate limits) |

Once you have a tushare token, export it (any of these works):

```bash
export TUSHARE_TOKEN=your_token_here          # current shell
echo 'export TUSHARE_TOKEN=...' >> ~/.zshrc    # persistent
```

…or write it into a local `.env` file in this directory:

```
TUSHARE_TOKEN=your_token_here
```

The demo runs **with or without** a tushare token — when absent it
skips the tushare sections and still produces the akshare side plus
the performance/visualization examples.

## 2. Project layout

```
stocktools/
├── README.md
├── requirements.txt
├── config.py               # token loading + feature flags + defaults
├── errors.py               # exception hierarchy + retry/backoff decorator
├── fetchers.py             # akshare vs tushare comparative fetchers
├── yfinance_fetchers.py    # yfinance (US equity + A-share via .SS/.SZ)
├── performance.py          # timing / completeness / agreement metrics
├── visualization.py        # price / returns / comparison charts
├── main.py                 # section-selectable entry point
└── output/                 # generated charts + offline-fallback cache
```

## 3. Running the demo

```bash
python3 main.py                  # run every section in order
python3 main.py --list           # list all sections
python3 main.py 1 7              # stock + yfinance only
python3 main.py yfinance compare # by name (prefix match supported)
python3 main.py 0 1 5            # mix numbers freely
```

Each section prints a short explanation, runs the comparison, and
shows sample output in formatted tables. Charts are saved to
`output/`.

## 4. Sections

| #  | Name        | Description |
|----|-------------|-------------|
| 0  | env         | Environment & configuration summary |
| 1  | stock       | Stock daily quotes — akshare vs tushare (Kweichow Moutai 600519) |
| 2  | index       | Index daily — SSE Composite (`000001.SH`) |
| 3  | income      | Income statement — quarterly fundamentals |
| 4  | viz         | Visualization — price overlay / returns histogram / comparison bars |
| 5  | perf        | Performance & completeness metrics |
| 6  | errors      | Error handling — bad ticker / simulated rate-limit / retry |
| 7  | yfinance    | yfinance cross-market — AAPL + 600519.SS |
| 8  | compare     | Three-way A-share comparison (akshare vs tushare vs yfinance) |

## 5. Normalized schema

All fetchers project their data onto a common schema so the three
sources are interchangeable downstream:

| Dataset          | Columns |
|------------------|---------|
| Stock / Index    | `date, open, high, low, close, volume, amount` |
| Income statement | `ann_date, end_date, revenue, n_income` |

yfinance does not provide `amount`, so that column is omitted on the
yfinance side.

## 6. Key design choices

- **Forward-adjusted (qfq) alignment** — `_ts_stock_daily` uses
  `ts.pro_bar(adj='qfq')` so tushare closes match akshare's
  forward-adjusted closes. Note: `pro_bar` internally calls
  `adj_factor`, whose free-tier limit is **1 req/hour**.
- **Multi-source fallback inside akshare** — Eastmoney first, Sina
  second, so a single endpoint outage doesn't fail the section.
- **Offline fallback for yfinance** — when Yahoo returns 429,
  `_offline_sample()` generates a deterministic, per-symbol
  synthetic series (`output/yf_sample/<symbol>.csv`) so the demo
  still runs end-to-end.
- **Robust error handling** — every fetcher goes through
  `@retry_on_network` (exponential backoff + jitter) and `_safe_call`
  (which traps exceptions and returns `(None, elapsed)`), so one
  provider failing never aborts the whole demo.
- **Lazy imports** — tushare and yfinance are imported inside their
  functions, so the demo runs even if those packages aren't
  installed (their sections just get skipped).

## 7. Example output

### Stock daily quotes (section 1)

```
[1] Stock daily quotes for 600519  (20240101 → 20240630)
  akshare : 117 rows × 7 cols             (3.792s)
  tushare : — (no data)                   (0.769s)

  akshare head:
      date    open    high     low   close    volume       amount
2024-01-02 1558.48 1561.38 1524.95 1531.22 3215644.0 5440082548.0
2024-01-03 1527.68 1540.50 1523.34 1539.39 2022929.0 3411400667.0
2024-01-04 1538.49 1538.49 1511.16 1516.68 2155107.0 3603970147.0
2024-01-05 1509.71 1525.45 1501.33 1511.55 2024286.0 3373155627.0
2024-01-08 1509.41 1510.32 1490.33 1493.95 2558620.0 4211918629.0
```

> The tushare side is empty here because its `adj_factor` endpoint is
> rate-limited to **1 req/hour** on the free tier — the demo logs the
> error and continues with the akshare side, illustrating the built-in
> robust error handling.

### Performance metrics (section 5)

```
── Stock daily quotes ──
| source   |   rows |   cols |   nan_ratio | latest_date   |   lag_days |   response_sec |
|----------|--------|--------|-------------|---------------|------------|----------------|
| akshare  |    117 |      7 |           0 | 2024-06-28    |        736 |         2.0259 |
| tushare  |      0 |      0 |         nan |               |            |         0.8993 |

── Index daily ──
| source   |   rows |   cols |   nan_ratio | latest_date   |   lag_days |   response_sec |
|----------|--------|--------|-------------|---------------|------------|----------------|
| akshare  |    117 |      6 |           0 | 2024-06-28    |        736 |         0.3853 |
| tushare  |      0 |      0 |         nan |               |            |         0.1023 |
```

### yfinance cross-market (section 7)

```
[y] yfinance US equity  AAPL  (2024-01-01 → 2024-06-30)
    · OFFLINE FALLBACK (loaded cached, 129 rows, symbol=AAPL).
      Yahoo returned no data — using a local sample so the demo
      still runs end-to-end.

  AAPL head:
      date       open       high        low      close    volume
2024-01-02 187.188740 188.040077 186.780124 187.185286 116123868
2024-01-03 187.106977 188.129994 185.613089 187.947382  96082768
2024-01-04 192.113832 192.349502 191.013283 191.991978  62925541

[y] yfinance A-share  600519.SS  (2024-01-01 → 2024-06-30)
    · OFFLINE FALLBACK (loaded cached, 129 rows, symbol=600519.SS).

  600519.SS head:
      date        open        high         low       close  volume
2024-01-02 1508.391931 1508.804845 1496.524720 1507.495784  375014
2024-01-03 1507.950651 1511.099419 1506.002345 1506.253991  278478
2024-01-04 1472.582445 1481.492881 1461.165373 1465.795075  279548
```

> When Yahoo returns HTTP 429 (rate-limited), the offline fallback
> serves a deterministic per-symbol synthetic series from
> `output/yf_sample/<symbol>.csv` so the demo still runs end-to-end.

### Visualization charts (section 4)

Three PNG charts are written to `output/` (and re-saved to
`docs/images/` for the README):

**Price overlay** — akshare vs. tushare close prices on a dual axis:

![Price overlay — 600519](docs/images/price_600519.png)

**Daily returns histogram** — distribution of daily log-returns for
each provider, overlaid for visual comparison:

![Daily returns — 600519](docs/images/returns_600519.png)

**Response-time comparison bars** — akshare vs. tushare wall-clock
fetch latency per dataset:

![Comparison bars — 600519](docs/images/comparison_600519.png)

## 8. Notes & known limitations

- akshare wraps public web endpoints (Sina, Eastmoney). Field names
  follow the source. Update frequency is real-time during trading hours.
- tushare serves cleaned historical data through a token-gated API.
  Free tier has rate limits and per-endpoint permission levels — in
  particular `adj_factor` is **1 req/hour**, which limits how often
  the qfq-aligned stock section can be re-run, and `income` may
  require a higher tier.
- Yahoo Finance enforces an unauthenticated rate limit (HTTP 429)
  that has grown stricter through 2025-2026. The offline fallback
  keeps the demo runnable, but for live yfinance data you may need
  to wait or switch networks.
- All network calls go through a shared retry/backoff layer
  (`errors.retry_on_network`) so transient failures are handled
  uniformly.
