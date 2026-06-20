# Indian Stock Trading System

See [CHANGELOG.md](CHANGELOG.md) for the tracked implementation history, verification results and known limitations.

A personal end-to-end trading research platform for Indian equities (NSE). Covers data ingestion, technical analysis, backtesting, signal generation, and a live dashboard — all open source and free-tier only.

---

## What This Does

1. **Data pipeline** — pulls OHLCV history for all 502 Nifty 500 stocks from 2008 to today, stored as Parquet files, refreshed automatically every weekday after market close via GitHub Actions
2. **Indicators** — 22 technical indicators (EMA, MACD, RSI, Bollinger Bands, ATR, OBV, 52-week stats, and more)
3. **Screener** — filter all 500 stocks by any technical condition in under 1 second
4. **Backtesting** — test strategies on 18 years of data with proper metrics (Sharpe, CAGR, max drawdown)
5. **Signals** — daily entry/exit/stop-loss recommendations for every stock
6. **Dashboard** — Streamlit app showing market overview, charts, screener results, and live signals

---

## Project Structure

```
Personal_TradingProject/
│
├── data/
│   ├── raw/              ← OHLCV Parquet files, one per stock (e.g. RELIANCE.NS.parquet)
│   ├── processed/        ← Stocks with indicators pre-computed (generated, not committed)
│   └── universe/         ← NSE index stock lists (nifty50.csv, nifty500.csv)
│
├── src/
│   ├── data/
│   │   ├── universe.py   ← Fetch Nifty 50/500 stock lists from NSE; cached as CSV
│   │   └── downloader.py ← yfinance bulk download; stores/updates Parquet files
│   │
│   ├── analysis/
│   │   ├── indicators.py ← 22 technical indicators (pure pandas/numpy, no TA-Lib)
│   │   └── screener.py   ← Screen all stocks by preset or custom filter function
│   │
│   ├── backtest/
│   │   ├── engine.py         ← [TODO] Vectorised backtest engine (vectorbt)
│   │   └── strategies/       ← [TODO] Strategy files (momentum, EMA cross, breakout…)
│   │
│   ├── signals/
│   │   └── generator.py      ← [TODO] Daily entry/exit/SL signal per stock
│   │
│   └── dashboard/
│       └── app.py            ← [TODO] Streamlit dashboard
│
├── scripts/
│   ├── initial_load.py   ← One-time: download 2008→today for all 500 stocks (~1 min)
│   └── daily_refresh.py  ← Incremental: update only what's changed since last run
│
├── tests/                ← Unit tests (pytest)
│
├── .github/
│   └── workflows/
│       └── daily_refresh.yml  ← GitHub Actions cron: runs daily_refresh.py at 6:30 PM IST
│
├── requirements.txt
├── CLAUDE.md             ← Instructions for AI assistant working on this repo
└── README.md             ← This file
```

---

## Setup

### 1. Clone and install dependencies

```bash
git clone https://github.com/Er-Shankar/Personal_TradingProject.git
cd Personal_TradingProject
pip install -r requirements.txt
```

### 2. Download historical data (one-time, ~1 minute)

```bash
python scripts/initial_load.py
```

This pulls all 502 Nifty 500 stocks from 2008-01-01 to today and stores them under `data/raw/`.

### 3. Daily refresh (run manually or let GitHub Actions handle it)

```bash
python scripts/daily_refresh.py
```

Only downloads what's missing since the last run — usually completes in under 30 seconds.

---

## Usage Examples

### Screen stocks

```python
from src.analysis.screener import screen

# Stocks with RSI < 35 and price above EMA200 (oversold in uptrend)
result = screen(preset="rsi_oversold")
print(result[["symbol", "company", "close", "rsi_14", "52w_pct"]])

# Custom filter
result = screen(
    custom_filter=lambda r: r["rsi_14"] < 40 and r["vol_ratio"] > 1.5,
    index="nifty500"
)
```

Available presets:

| Preset | Description |
|---|---|
| `rsi_oversold` | RSI < 35 AND price > EMA200 |
| `rsi_overbought` | RSI > 70 AND price > EMA50 |
| `ema_crossover_bullish` | EMA20 > EMA50 AND price > EMA200 |
| `breakout_52w_high` | Within 2% of 52w high AND volume > 1.5x avg |
| `macd_bullish_crossover` | MACD > signal AND histogram positive |
| `mean_reversion` | BB% < 0.1 AND RSI < 40 |
| `high_volume_momentum` | Volume > 2x avg AND ROC > 5% AND RSI < 70 |

### Load and compute indicators

```python
from src.data.downloader import load_symbol
from src.analysis.indicators import add_all_indicators

df = load_symbol("RELIANCE.NS")
df = add_all_indicators(df)
print(df[["date", "close", "rsi_14", "ema_200", "macd"]].tail())
```

### Load stock universe

```python
from src.data.universe import load_universe

universe = load_universe("nifty500")   # 502 stocks
universe = load_universe("nifty50")    # 50 stocks
```

---

## Data Sources

| Source | What | Cost |
|---|---|---|
| [yfinance](https://github.com/ranaroussi/yfinance) | OHLCV daily history (primary) | Free, no API key |
| [NSE India](https://www.nseindia.com) | Stock universe lists (Nifty 50/500) | Free |

**Coverage:** 502 NSE stocks, daily OHLCV, 2008-01-01 to yesterday. Most large-caps go back to 2000.

---

## Daily Signals

Every weekday after market close, `data/signals/latest.csv` is auto-updated with signals for all 502 stocks:

```python
from src.signals.generator import load_latest_signals

df = load_latest_signals()
buys  = df[df["signal"] == "BUY"].head(10)
sells = df[df["signal"] == "SELL"]
print(buys[["symbol", "company", "close", "entry", "stop_loss", "target", "rr_ratio", "score"]])
```

Signal columns: `symbol`, `close`, `signal` (BUY/SELL/HOLD), `score` (-100 to +100), `confidence` (%), `entry`, `stop_loss`, `target`, `rr_ratio`, `rsi_14`, `ema_trend`, `reasons`

Scoring model (7 factors, cumulative):

| Factor | Bullish | Bearish |
|---|---|---|
| Price vs EMA200 | +20 | -20 |
| EMA20 vs EMA50 | +15 | -15 |
| MACD vs signal | +15 | -15 |
| RSI zone | up to +20 | up to -20 |
| Bollinger position | +10 | -10 |
| 52-week position | +10 | -5 |
| Volume confirmation | ±5 | ±5 |

Score ≥ 40 → **BUY**, Score ≤ -40 → **SELL**, otherwise **HOLD**

Stop-loss = Entry − 2×ATR(14) | Target = Entry + 3×ATR(14) | R:R = 1.5

---

## Automation (GitHub Actions)

The workflow in `.github/workflows/daily_refresh.yml` runs every weekday at **6:30 PM IST** (after NSE closes at 3:30 PM IST). It:
1. Installs dependencies
2. Runs `scripts/daily_refresh.py`
3. Commits updated Parquet files back to the repo

No server needed — it runs free on GitHub's infrastructure.

---

## Dashboard

The primary interface is now the Flask research terminal:

```bash
python run_web.py
# http://localhost:5001
```

Recommendations are evidence-gated rather than simple BUY scores. Open a result's
**Decision Dossier** to trace market regime → stock evidence → walk-forward validation
→ current strategy state → entry/SL/exit → 0.5% risk position size. The generic
technical score is shown only as market context and never substituted for a strategy signal.

Post-market research and optional Slack alerts:

```bash
export SLACK_WEBHOOK_URL="https://hooks.slack.com/services/..."  # optional
python scripts/daily_research.py nifty50
```

The Streamlit app remains available as a legacy interface:

```bash
streamlit run src/dashboard/app.py
# Opens at http://localhost:8501
```

5 pages:

| Page | What it shows |
|---|---|
| 📊 Market Overview | Nifty 50 chart, signal mix donut, sector heatmap, top BUY table |
| 🎯 Today's Signals | All 502 stocks with BUY/SELL/HOLD, filters by signal/sector/confidence, detail card with entry/SL/target |
| 🔍 Stock Explorer | Candlestick + EMA/BB overlays, RSI and MACD subplots, live signal for any stock |
| ⚡ Screener | Run any of 7 presets on Nifty 50 or 500, sector breakdown chart |
| 📈 Backtest | Run all 3 strategies on any stock, CAGR bar chart vs buy-and-hold, full metric cards |

---

## Tech Stack

| Layer | Tool |
|---|---|
| Data | `yfinance`, `pandas`, `pyarrow` |
| Indicators | Pure pandas/numpy (no TA-Lib compile issues) |
| Backtesting | `vectorbt` (planned) |
| Dashboard | `streamlit` + `plotly` (planned) |
| Automation | GitHub Actions (free tier) |
| Storage | Parquet files (compact, fast, Git-friendly) |

---

## Backtesting

Run strategies on any stock or the full Nifty 50/500 universe:

```python
from src.backtest.runner import backtest_single_stock, backtest_universe

# Compare all strategies on one stock
result = backtest_single_stock("HDFCBANK.NS")
print(result)

# Sweep all strategies across Nifty 50
df = backtest_universe(index="nifty50")
```

Validated backtest results (2008–2026, ₹1L initial capital):

| Strategy | Best stock | CAGR | Sharpe | Max DD |
|---|---|---|---|---|
| EMA Crossover | BAJFINANCE | 36% | 1.10 | -99% |
| Mean Reversion | HDFCBANK | 10% | 0.80 | -86% |
| Momentum Top-10 | Portfolio | **18.4%** | 0.43 | -45% |
| Buy & Hold (Nifty) | — | 8.6% | 0.23 | -68% |

**Momentum strategy turned ₹1L → ₹22.6L in 18 years (18.4% CAGR).**

---

## Roadmap

- [x] Data pipeline — 502 stocks, 2008→today, daily auto-refresh
- [x] Technical indicators — 22 indicators (EMA, MACD, RSI, BB, ATR, OBV, 52w)
- [x] Screener — 7 presets, custom filter support
- [x] Backtesting engine — EMA cross, mean reversion, breakout, momentum (portfolio)
- [x] Signal generator — daily BUY/SELL/HOLD with entry, stop-loss, target, confidence score
- [x] Streamlit dashboard — market overview, charts, screener, signals, backtest results
- [x] Flask trading terminal with Stock Explorer, Strategy Lab and recommendations
- [x] Reconciled next-open ledger with costs, stops, trailing stops and MAE/MFE
- [x] Rolling walk-forward eligibility gate and strategy-specific setup states
- [x] Decision Dossier, position sizing, exports, audit schema and Slack alerts
- [ ] Point-in-time index constituents to remove survivorship bias
- [ ] Full portfolio lifecycle UI and optional contextual fundamentals

---

## Contributing / Personal Use

This is a personal research project. Feel free to fork and adapt. Not financial advice.
