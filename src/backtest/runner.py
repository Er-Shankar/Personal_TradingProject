"""
Strategy runner: run one or all strategies on a single stock or the full universe.
Produces a comparison table with metrics for every strategy vs buy-and-hold.
"""

import sys
import logging
from pathlib import Path

import pandas as pd
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.data.downloader import load_symbol
from src.data.universe import load_universe
from src.analysis.indicators import add_all_indicators
from src.backtest.engine import run_backtest, compare_to_buyhold
from src.backtest.strategies import (
    ema_cross, mean_reversion, breakout,
    supertrend, donchian, adx_ema_cross, zscore_reversion, momentum_52w,
)

log = logging.getLogger(__name__)

SINGLE_STOCK_STRATEGIES = {
    "EMA Cross":         ema_cross.generate_signals,
    "ADX EMA Cross":     adx_ema_cross.generate_signals,
    "SuperTrend":        supertrend.generate_signals,
    "Mean Reversion":    mean_reversion.generate_signals,
    "Z-Score Reversion": zscore_reversion.generate_signals,
    "Breakout":          breakout.generate_signals,
    "Donchian":          donchian.generate_signals,
    "52W Momentum":      momentum_52w.generate_signals,
}


def backtest_single_stock(
    yf_symbol: str,
    initial_capital: float = 100_000,
    start_date: str = "2008-01-01",
) -> pd.DataFrame:
    """
    Run all single-stock strategies on one symbol.
    Returns a DataFrame comparing strategy metrics vs buy-and-hold.
    """
    df = load_symbol(yf_symbol)
    df = df[df["date"] >= start_date].reset_index(drop=True)

    if len(df) < 300:
        raise ValueError(f"{yf_symbol} has insufficient data ({len(df)} rows)")

    df = add_all_indicators(df)
    bh = compare_to_buyhold(df, initial_capital)

    rows = []
    for name, signal_fn in SINGLE_STOCK_STRATEGIES.items():
        try:
            df_sig = signal_fn(df.copy())
            metrics, trades, _ = run_backtest(df_sig, initial_capital=initial_capital)
            rows.append({
                "strategy":     name,
                "trades":       metrics.get("total_trades", 0),
                "win_rate":     metrics.get("win_rate", 0),
                "cagr":         metrics.get("cagr", 0),
                "sharpe":       metrics.get("sharpe", 0),
                "max_dd":       metrics.get("max_drawdown", 0),
                "profit_factor":metrics.get("profit_factor", 0),
                "avg_days":     metrics.get("avg_days_held", 0),
                "total_return": metrics.get("total_return", 0),
            })
        except Exception as e:
            log.warning(f"{name} failed on {yf_symbol}: {e}")

    # Add buy-and-hold row
    rows.append({
        "strategy":     "Buy & Hold",
        "trades":       1,
        "win_rate":     "-",
        "cagr":         bh["cagr"],
        "sharpe":       bh["sharpe"],
        "max_dd":       bh["max_drawdown"],
        "profit_factor":"-",
        "avg_days":     "-",
        "total_return": bh["total_return"],
    })

    return pd.DataFrame(rows)


def get_equity_curves(
    yf_symbol: str,
    initial_capital: float = 100_000,
    start_date: str = "2008-01-01",
) -> tuple[pd.DataFrame, dict]:
    """
    Run all strategies and buy-and-hold, returning both metrics and equity curves.
    Returns (metrics_df, {strategy_name: equity_series})
    """
    df = load_symbol(yf_symbol)
    df = df[df["date"] >= start_date].reset_index(drop=True)
    if len(df) < 300:
        raise ValueError(f"{yf_symbol} has insufficient data")

    df = add_all_indicators(df)
    bh = compare_to_buyhold(df, initial_capital)

    # Buy-and-hold equity curve
    price = df.set_index("date")["close"]
    bh_equity = (price / price.iloc[0] * initial_capital).rename("Buy & Hold")

    rows = []
    equity_curves = {"Buy & Hold": bh_equity}

    for name, signal_fn in SINGLE_STOCK_STRATEGIES.items():
        try:
            df_sig = signal_fn(df.copy())
            metrics, trades, equity = run_backtest(df_sig, initial_capital=initial_capital)
            equity_curves[name] = equity.rename(name)
            rows.append({
                "strategy":     name,
                "trades":       metrics.get("total_trades", 0),
                "win_rate":     metrics.get("win_rate", 0),
                "cagr":         metrics.get("cagr", 0),
                "sharpe":       metrics.get("sharpe", 0),
                "max_dd":       metrics.get("max_drawdown", 0),
                "profit_factor":metrics.get("profit_factor", 0),
                "avg_days":     metrics.get("avg_days_held", 0),
                "total_return": metrics.get("total_return", 0),
            })
        except Exception as e:
            log.warning(f"{name} failed: {e}")

    rows.append({
        "strategy": "Buy & Hold", "trades": 1, "win_rate": "-",
        "cagr": bh["cagr"], "sharpe": bh["sharpe"],
        "max_dd": bh["max_drawdown"], "profit_factor": "-",
        "avg_days": "-", "total_return": bh["total_return"],
    })

    return pd.DataFrame(rows), equity_curves


def backtest_universe(
    index: str = "nifty50",
    start_date: str = "2008-01-01",
    initial_capital: float = 100_000,
) -> pd.DataFrame:
    """
    Run all strategies on every stock in the index.
    Returns a summary DataFrame: one row per (symbol, strategy).
    """
    universe = load_universe(index)
    all_rows = []

    for _, row in tqdm(universe.iterrows(), total=len(universe), desc=f"Backtesting {index}"):
        sym = row["yf_symbol"]
        try:
            df = load_symbol(sym)
            df = df[df["date"] >= start_date].reset_index(drop=True)
            if len(df) < 300:
                continue
            df = add_all_indicators(df)
            bh = compare_to_buyhold(df, initial_capital)

            for name, signal_fn in SINGLE_STOCK_STRATEGIES.items():
                try:
                    df_sig = signal_fn(df.copy())
                    metrics, _, _ = run_backtest(df_sig, initial_capital=initial_capital)
                    all_rows.append({
                        "symbol":       row["symbol"],
                        "company":      row["company_name"],
                        "sector":       row["sector"],
                        "strategy":     name,
                        "cagr":         metrics.get("cagr", 0),
                        "sharpe":       metrics.get("sharpe", 0),
                        "max_dd":       metrics.get("max_drawdown", 0),
                        "win_rate":     metrics.get("win_rate", 0),
                        "trades":       metrics.get("total_trades", 0),
                        "total_return": metrics.get("total_return", 0),
                        "bh_cagr":      bh["cagr"],
                        "alpha":        round(metrics.get("cagr", 0) - bh["cagr"], 2),
                    })
                except Exception:
                    continue
        except Exception:
            continue

    return pd.DataFrame(all_rows)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    # ── Test 1: single stock deep-dive ────────────────────────────────────────
    print("=" * 60)
    print("SINGLE STOCK: RELIANCE.NS (2008–today)")
    print("=" * 60)
    result = backtest_single_stock("RELIANCE.NS")
    print(result.to_string(index=False))

    print()
    print("=" * 60)
    print("SINGLE STOCK: TCS.NS (2008–today)")
    print("=" * 60)
    result2 = backtest_single_stock("TCS.NS")
    print(result2.to_string(index=False))

    # ── Test 2: universe sweep on Nifty 50 ───────────────────────────────────
    print()
    print("=" * 60)
    print("UNIVERSE SWEEP: Nifty 50 — Best performing strategy per stock")
    print("=" * 60)
    universe_result = backtest_universe(index="nifty50")

    # Best strategy per stock by CAGR
    best = (
        universe_result
        .sort_values("cagr", ascending=False)
        .groupby("symbol")
        .first()
        .reset_index()
        [["symbol", "company", "strategy", "cagr", "sharpe", "max_dd", "alpha"]]
        .sort_values("cagr", ascending=False)
    )
    print(best.head(15).to_string(index=False))

    print()
    print("Strategy win counts (times it was best for a stock):")
    print(universe_result.loc[universe_result.groupby("symbol")["cagr"].idxmax(), "strategy"].value_counts().to_string())
