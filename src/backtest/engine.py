"""
Backtest engine: simulate trades from a signal series and compute performance metrics.

Signal convention (signal column in DataFrame):
   1  = enter long (buy next open)
  -1  = exit long  (sell next open)
   0  = hold current position

Entry/exit price: next day's open after the signal fires (realistic — avoids look-ahead).
Costs: 0.2% round-trip (0.1% brokerage each side + 0.1% STT on sell, India delivery).
"""

import numpy as np
import pandas as pd

ROUND_TRIP_COST = 0.002   # 0.2% total per trade
RISK_FREE_RATE  = 0.06    # 6% annualised (India 91-day T-bill approx)
TRADING_DAYS    = 252


def _generate_trades(df: pd.DataFrame, signal_col: str = "signal") -> pd.DataFrame:
    """
    Walk through signals and build a list of completed trades.
    Returns DataFrame with columns: entry_date, exit_date, entry_price, exit_price, return_pct
    """
    trades = []
    in_position = False
    entry_date = entry_price = None

    signals = df[signal_col].values
    opens   = df["open"].values
    dates   = df["date"].values

    for i in range(len(df) - 1):
        sig = signals[i]
        next_open = opens[i + 1]
        next_date = dates[i + 1]

        if not in_position and sig == 1:
            in_position  = True
            entry_price  = next_open
            entry_date   = next_date

        elif in_position and sig == -1:
            exit_price = next_open * (1 - ROUND_TRIP_COST)
            ret = (exit_price - entry_price) / entry_price
            trades.append({
                "entry_date":   pd.Timestamp(entry_date),
                "exit_date":    pd.Timestamp(next_date),
                "entry_price":  round(entry_price, 2),
                "exit_price":   round(next_open, 2),
                "return_pct":   round(ret * 100, 3),
                "days_held":    (pd.Timestamp(next_date) - pd.Timestamp(entry_date)).days,
            })
            in_position = False
            entry_price = entry_date = None

    # Close any open position at last available price
    if in_position:
        last = df.iloc[-1]
        exit_price = last["close"] * (1 - ROUND_TRIP_COST)
        ret = (exit_price - entry_price) / entry_price
        trades.append({
            "entry_date":   pd.Timestamp(entry_date),
            "exit_date":    pd.Timestamp(last["date"]),
            "entry_price":  round(entry_price, 2),
            "exit_price":   round(last["close"], 2),
            "return_pct":   round(ret * 100, 3),
            "days_held":    (pd.Timestamp(last["date"]) - pd.Timestamp(entry_date)).days,
        })

    return pd.DataFrame(trades)


def _build_equity_curve(
    df: pd.DataFrame,
    trades: pd.DataFrame,
    initial_capital: float,
) -> pd.Series:
    """
    Build daily equity curve.
    - During a trade: capital grows/falls with the price.
    - Between trades: equity holds the exit value of the last completed trade
      (cash sitting idle, no reset to initial capital).
    """
    price_series = df.set_index("date")["close"]
    # Start with NaN so ffill carries the correct capital across idle periods
    equity = pd.Series(np.nan, index=price_series.index, dtype=float)
    equity.iloc[0] = initial_capital  # seed the first day

    if trades.empty:
        return equity.ffill()

    capital = initial_capital
    for _, t in trades.iterrows():
        mask = (price_series.index >= t["entry_date"]) & (price_series.index <= t["exit_date"])
        period = price_series[mask]
        if period.empty:
            continue
        growth = period / period.iloc[0]
        equity[mask] = capital * growth
        capital = capital * (1 + t["return_pct"] / 100)

    # ffill fills idle periods with the last known equity value (not initial_capital)
    return equity.ffill()


def _compute_metrics(
    trades: pd.DataFrame,
    equity: pd.Series,
    initial_capital: float,
) -> dict:
    """Compute standard strategy performance metrics."""
    if trades.empty or len(equity) < 2:
        return {"error": "No trades generated"}

    total_days  = (equity.index[-1] - equity.index[0]).days
    years        = total_days / 365.25
    final_value  = equity.iloc[-1]

    cagr = (final_value / initial_capital) ** (1 / years) - 1 if years > 0 else 0

    daily_returns = equity.pct_change().dropna()
    excess_returns = daily_returns - RISK_FREE_RATE / TRADING_DAYS
    sharpe = (
        excess_returns.mean() / excess_returns.std() * np.sqrt(TRADING_DAYS)
        if excess_returns.std() > 0 else 0
    )

    rolling_max = equity.cummax()
    drawdowns   = (equity - rolling_max) / rolling_max
    max_drawdown = drawdowns.min()

    rets = trades["return_pct"]
    winners = rets[rets > 0]
    losers  = rets[rets <= 0]

    gross_profit = winners.sum() if not winners.empty else 0
    gross_loss   = abs(losers.sum()) if not losers.empty else 0
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")

    return {
        "total_trades":   len(trades),
        "win_rate":       round(len(winners) / len(trades) * 100, 1) if len(trades) else 0,
        "cagr":           round(cagr * 100, 2),
        "sharpe":         round(sharpe, 3),
        "max_drawdown":   round(max_drawdown * 100, 2),
        "profit_factor":  round(profit_factor, 2),
        "avg_return":     round(rets.mean(), 2),
        "avg_days_held":  round(trades["days_held"].mean(), 1),
        "total_return":   round((final_value / initial_capital - 1) * 100, 2),
        "final_value":    round(final_value, 2),
    }


def run_backtest(
    df: pd.DataFrame,
    signal_col: str = "signal",
    initial_capital: float = 100_000,
) -> tuple[dict, pd.DataFrame, pd.Series]:
    """
    Run a backtest on a single stock.

    Args:
        df: OHLCV DataFrame with a signal column (1=buy, -1=sell, 0=hold)
        signal_col: name of the signal column
        initial_capital: starting capital in INR

    Returns:
        (metrics dict, trades DataFrame, equity_curve Series)
    """
    df = df.copy().sort_values("date").reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])

    trades   = _generate_trades(df, signal_col)
    equity   = _build_equity_curve(df, trades, initial_capital)
    metrics  = _compute_metrics(trades, equity, initial_capital)

    return metrics, trades, equity


def compare_to_buyhold(
    df: pd.DataFrame,
    initial_capital: float = 100_000,
) -> dict:
    """Return buy-and-hold benchmark metrics for the same period."""
    df = df.copy().sort_values("date").reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])

    prices = df.set_index("date")["close"]
    equity = prices / prices.iloc[0] * initial_capital

    total_days = (df["date"].iloc[-1] - df["date"].iloc[0]).days
    years = total_days / 365.25
    cagr = (equity.iloc[-1] / initial_capital) ** (1 / years) - 1 if years > 0 else 0

    daily_returns = equity.pct_change().dropna()
    excess = daily_returns - RISK_FREE_RATE / TRADING_DAYS
    sharpe = excess.mean() / excess.std() * np.sqrt(TRADING_DAYS) if excess.std() > 0 else 0

    dd = (equity - equity.cummax()) / equity.cummax()

    return {
        "cagr":         round(cagr * 100, 2),
        "sharpe":       round(sharpe, 3),
        "max_drawdown": round(dd.min() * 100, 2),
        "total_return": round((equity.iloc[-1] / initial_capital - 1) * 100, 2),
    }


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from src.data.downloader import load_symbol
    from src.analysis.indicators import add_all_indicators

    print("Engine smoke test — random buy/sell signals on RELIANCE.NS")
    df = load_symbol("RELIANCE.NS")
    df = add_all_indicators(df)

    # Inject a naive signal: buy every Jan 1, sell every Jul 1
    df["signal"] = 0
    df.loc[df["date"].dt.month == 1, "signal"] = 1
    df.loc[df["date"].dt.month == 7, "signal"] = -1

    metrics, trades, equity = run_backtest(df, initial_capital=100_000)
    bh = compare_to_buyhold(df, initial_capital=100_000)

    print(f"\nStrategy metrics:")
    for k, v in metrics.items():
        print(f"  {k:18}: {v}")

    print(f"\nBuy-and-hold benchmark:")
    for k, v in bh.items():
        print(f"  {k:18}: {v}")

    print(f"\nSample trades:")
    print(trades.head(5).to_string(index=False))
