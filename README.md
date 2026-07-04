# stocktools — akshare × tushare comparison demo

> **GitHub**: <https://github.com/hailuo1976/stocktools>

A small, self-contained demonstration that fetches the **same financial
indicators** from two popular Chinese-market data libraries and compares
them side-by-side on response time, data completeness, and update
frequency.

## 1. Environment setup

```bash
# Python 3.9+ required (tested on 3.14)
python3 -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

### API authentication

| Library   | Auth       | How to get it |
|-----------|------------|---------------|
| akshare   | **none**   | Public endpoints, just `pip install akshare` and use |
| tushare   | **token**  | Register at <https://tushare.pro>, copy your token from the user page |

Once you have a tushare token, export it (any of these works):

```bash
export TUSHARE_TOKEN=your_token_here          # current shell
echo 'export TUSHARE_TOKEN=...' >> ~/.zshrc    # persistent
```

…or write it into a local `.env` file in this directory:

```
TUSHARE_TOKEN=your_token_here
```

The demo runs **with or without** a tushare token — when absent it skips
the tushare sections and still produces the akshare side plus the
performance/visualization examples.

## 2. Project layout

```
stocktools/
├── README.md
├── requirements.txt
├── config.py              # token loading + feature flags
├── fetchers.py            # comparative data fetching (akshare vs tushare)
├── visualization.py       # charts & analysis
├── performance.py         # timing, completeness, frequency metrics
├── errors.py              # exception hierarchy + retry decorator
└── main.py                # entry point — runs every section with output
```

## 3. Running the demo

```bash
python3 main.py
```

Each section prints a short explanation, runs the comparison, and shows
sample output in formatted tables. Charts are saved to `output/`.

## 4. What the demo covers

1. **Stock quotes** — daily price for `600519.SH` (Kweichow Moutai)
2. **Index data** — SSE Composite Index (`000001.SH`)
3. **Financial statements** — quarterly income statement of a listed company
4. **Visualization** — price line chart, return distribution, comparison bar chart
5. **Performance** — timing, row count, column count, update-lag check
6. **Error handling** — bad ticker, network timeout, rate-limit (429) recovery

## 5. Notes

- akshare wraps public web endpoints (Sina, Eastmoney, etc.). Field names
  follow the source. Update frequency is real-time during trading hours.
- tushare serves cleaned historical data through a token-gated API. Free
  tier has rate limits and per-endpoint permission levels.
- All network calls in the demo go through a shared retry/backoff layer
  (`errors.retry_on_network`) so transient failures are handled uniformly.
