# CLAUDE.md — AI Assistant Instructions

This file tells Claude (and any AI assistant) how to work in this codebase.
**Update this file whenever a significant module is added, renamed, or restructured.**
Record user-visible releases and verification notes in `CHANGELOG.md` as well.

---

## Project Summary

Personal Indian equity trading research platform. Python-only. NSE-focused.
Goal: data → indicators → backtests → daily signals → live dashboard.

**GitHub:** https://github.com/Er-Shankar/Personal_TradingProject
**Username:** Er-Shankar

---

## Current State (last updated: 2026-06-20)

### What is built and validated

| Module | File | Status |
|---|---|---|
| Universe fetcher | `src/data/universe.py` | Done — fetches Nifty 50/100/200/500 from NSE |
| Data downloader | `src/data/downloader.py` | Done — yfinance bulk download, parquet storage |
| Initial load script | `scripts/initial_load.py` | Done — 502 stocks, 2008→today downloaded |
| Daily refresh | `scripts/daily_refresh.py` | Done — incremental, smart (skips up-to-date stocks) |
| GitHub Actions | `.github/workflows/daily_refresh.yml` | Done — 6:30 PM IST weekdays |
| Indicators | `src/analysis/indicators.py` | Done — 22 indicators (see list below) |
| Screener | `src/analysis/screener.py` | Done — 7 presets + custom filter |
| Backtest engine | `src/backtest/engine.py` | Done — trade sim, equity curve, metrics |
| EMA Cross | `src/backtest/strategies/ema_cross.py` | Done |
| Mean Reversion | `src/backtest/strategies/mean_reversion.py` | Done |
| Breakout | `src/backtest/strategies/breakout.py` | Done |
| Momentum | `src/backtest/strategies/momentum.py` | Done — portfolio-level, monthly rebalance |
| Strategy runner | `src/backtest/runner.py` | Done — single stock + universe sweep |
| Signal generator | `src/signals/generator.py` | Done — BUY/SELL/HOLD + entry/SL/target |
| Daily signal script | `scripts/generate_signals.py` | Done — writes data/signals/latest.csv |

| Dashboard | `src/dashboard/app.py` | Done — 5 pages, dark theme, Plotly charts |
| Flask terminal | `src/web/` | Primary UI — decision dossiers, strict recommendations, alerts |
| Research service | `src/web/services/research.py` | Walk-forward gate, regimes, setup states, trade plans, sizing |
| Alert service | `src/web/services/alerts.py` | SQLite alert center + optional Slack webhook |

### What is not yet built

- Point-in-time constituent history (survivorship bias remains disclosed)
- Live broker execution (intentionally out of scope)
- Full fundamental valuation workflow (intentionally deferred)

## Evidence-gated recommendations

- Generic BUY/SELL scores are context only; strategy signals drive setup state.
- States: WAIT, READY, ACTIVE, EXIT, INVALID.
- Actionable requires the strict rolling walk-forward gate and a current entry/active signal.
- Default risk is 0.5% of ₹1L with a 10% single-position cap.
- Run `python scripts/daily_research.py nifty50` after data/signals refresh.
- `SLACK_WEBHOOK_URL` is optional; missing configuration never breaks analysis.

---

## Data

- **Location:** `data/raw/<SYMBOL>.parquet` — one file per NSE stock
- **Format:** columns `[date, open, high, low, close, volume]`, date is UTC naive
- **Universe:** `data/universe/nifty500.csv` and `nifty50.csv`
- **Coverage:** 502 stocks, 2008-01-01 to yesterday, ~77 MB total
- **Symbol format:** yfinance uses `.NS` suffix (e.g. `RELIANCE.NS`)

### Loading data

```python
from src.data.downloader import load_symbol
df = load_symbol("RELIANCE.NS")   # returns sorted DataFrame, date as datetime
```

### Loading universe

```python
from src.data.universe import load_universe
universe = load_universe("nifty500")   # columns: symbol, yf_symbol, company_name, sector, isin
```

---

## Indicators (src/analysis/indicators.py)

All functions take a DataFrame with `[date, open, high, low, close, volume]` and return the same DF with new columns appended. Pure pandas/numpy — no TA-Lib dependency.

| Function | Columns added |
|---|---|
| `add_trend_indicators()` | `ema_20`, `ema_50`, `ema_200`, `macd`, `macd_signal`, `macd_hist` |
| `add_rsi(period=14)` | `rsi_14` |
| `add_stochastic()` | `stoch_k`, `stoch_d` |
| `add_roc(period=10)` | `roc_10` |
| `add_bollinger_bands()` | `bb_mid`, `bb_upper`, `bb_lower`, `bb_width`, `bb_pct` |
| `add_atr(period=14)` | `atr_14` |
| `add_volume_indicators()` | `vol_ma`, `vol_ratio`, `obv` |
| `add_52w_stats()` | `52w_high`, `52w_low`, `52w_pct` |
| `add_all_indicators()` | All of the above |

---

## Signals (src/signals/generator.py)

```python
from src.signals.generator import generate_all_signals, load_latest_signals, save_signals

df = generate_all_signals("nifty500")   # ~4 seconds for 502 stocks
save_signals(df)                         # writes data/signals/latest.csv
df = load_latest_signals()               # load saved signals
```

**Signal columns:** symbol, close, signal (BUY/SELL/HOLD), score (-100→+100), confidence (%), entry, stop_loss, target, rr_ratio, rsi_14, ema_trend, macd_trend, bb_pct, vol_ratio, 52w_pct, atr_14, reasons

**Score thresholds:** ≥40 = BUY, ≤-40 = SELL, else HOLD

**SL/Target formula:** stop_loss = entry - 2×ATR14, target = entry + 3×ATR14 (R:R always 1.5)

**Validated output (2026-06-20):** 116 BUY, 29 SELL, 333 HOLD across 478 stocks

## Backtesting (src/backtest/)

```python
from src.backtest.runner import backtest_single_stock, backtest_universe
from src.backtest.engine import run_backtest, compare_to_buyhold

# Single stock: returns comparison DataFrame (all strategies vs buy-and-hold)
result = backtest_single_stock("RELIANCE.NS")

# Universe: returns one row per (symbol, strategy)
df = backtest_universe(index="nifty50")
```

**Engine conventions:**
- Signal: `1` = buy (next open), `-1` = sell (next open), `0` = hold
- Entry/exit price: **next day's open** after signal (no look-ahead bias)
- Transaction cost: 0.2% round-trip (0.1% brokerage each side + STT)
- Risk-free rate: 6% annualised (India 91-day T-bill)
- Sharpe: annualised over 252 trading days

**Validated results (2008–2026, Nifty 50):**
- Momentum Top-10: 18.4% CAGR, Sharpe 0.43, max DD -45% → ₹1L becomes ₹22.6L
- EMA Cross best stock (BAJFINANCE): 36% CAGR, Sharpe 1.10
- EMA Cross wins on 32/50 Nifty stocks vs Mean Reversion on 18/50

## Screener (src/analysis/screener.py)

```python
from src.analysis.screener import screen, PRESETS

result = screen(preset="rsi_oversold", index="nifty500")
result = screen(custom_filter=lambda r: r["rsi_14"] < 30, index="nifty50")
```

Available presets: `rsi_oversold`, `rsi_overbought`, `ema_crossover_bullish`,
`breakout_52w_high`, `macd_bullish_crossover`, `mean_reversion`, `high_volume_momentum`

---

## Rules for this codebase

1. **Always validate after writing** — run the module's `__main__` block and confirm output before marking done
2. **Storage is Parquet** — never write CSVs for OHLCV data (Parquet is 3–5× smaller and faster)
3. **No TA-Lib** — use pure pandas/numpy for indicators; TA-Lib requires OS-level compilation and breaks on many machines
4. **Symbol format** — always use `.NS` suffix for NSE stocks in yfinance calls
5. **Date column** — always keep `date` as a proper `datetime64` column, UTC-naive, not as the index
6. **Add to README roadmap** — whenever a TODO item is completed, check it off in `README.md`
7. **Update this file** — whenever a new module is added or a major change is made, update the "Current State" table and the relevant section here

---

## Key dependencies

```
yfinance       — data download (no API key needed)
pandas         — data manipulation
pyarrow        — parquet read/write
numpy          — numerical computations
tqdm           — progress bars
requests       — HTTP for NSE universe downloads
streamlit      — dashboard (planned)
plotly         — charts (planned)
vectorbt       — backtesting (planned)
```

---

## Running things

```bash
# First-time setup
python scripts/initial_load.py

# Daily refresh (normally handled by GitHub Actions)
python scripts/daily_refresh.py

# Run screener
python src/analysis/screener.py

# Run indicators on a single stock
python src/analysis/indicators.py
```
