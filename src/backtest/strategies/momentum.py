"""
Momentum Strategy (Portfolio Level)
Buys the top N stocks by 6-month return, rebalances monthly.
Works across the full universe — not a single-stock signal.

Returns a signals DataFrame indexed by date with one column per stock (1=hold, 0=out).
"""

import pandas as pd
import numpy as np
from pathlib import Path


def run_momentum_backtest(
    universe_symbols: list[str],
    top_n: int = 20,
    lookback_months: int = 6,
    rebalance_freq: str = "ME",       # month-end
    initial_capital: float = 100_000,
    start_date: str = "2008-01-01",
    end_date: str | None = None,
) -> tuple[dict, pd.DataFrame, pd.Series]:
    """
    Portfolio momentum backtest across a universe of stocks.

    Returns:
        (metrics dict, monthly_holdings DataFrame, equity_curve Series)
    """
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
    from src.data.downloader import load_symbol
    from src.backtest.engine import RISK_FREE_RATE, TRADING_DAYS

    # Load all close prices into a single wide DataFrame
    closes = {}
    for sym in universe_symbols:
        try:
            df = load_symbol(sym)
            closes[sym] = df.set_index("date")["close"]
        except FileNotFoundError:
            continue

    if not closes:
        return {"error": "No data loaded"}, pd.DataFrame(), pd.Series(dtype=float)

    prices = pd.DataFrame(closes).sort_index()
    prices.index = pd.to_datetime(prices.index)

    if end_date:
        prices = prices[prices.index <= end_date]
    prices = prices[prices.index >= start_date]
    prices = prices.ffill()

    # Monthly rebalance dates
    rebalance_dates = prices.resample(rebalance_freq).last().index

    capital = initial_capital
    equity_points = {prices.index[0]: capital}
    holdings_log = []

    for i in range(lookback_months, len(rebalance_dates) - 1):
        rebal_date  = rebalance_dates[i]
        next_date   = rebalance_dates[i + 1]
        lookback_start = rebalance_dates[i - lookback_months]

        # Compute 6-month returns up to this rebalance date
        period_prices = prices.loc[lookback_start:rebal_date]
        if period_prices.empty:
            continue

        momentum = (period_prices.iloc[-1] / period_prices.iloc[0] - 1).dropna()
        top_stocks = momentum.nlargest(top_n).index.tolist()

        # Hold this portfolio until next rebalance
        hold_prices = prices.loc[rebal_date:next_date, top_stocks].dropna(how="all")
        if hold_prices.empty or len(hold_prices) < 2:
            continue

        # Equal-weight portfolio return for this period
        period_returns = hold_prices.pct_change().dropna()
        portfolio_return = period_returns.mean(axis=1)      # equal weight across top_n
        cumulative = (1 + portfolio_return).cumprod()

        # Build equity for this period
        period_equity = capital * cumulative
        for date, val in period_equity.items():
            equity_points[date] = val

        capital = period_equity.iloc[-1] * (1 - 0.002)     # 0.2% rebalance cost
        holdings_log.append({
            "rebal_date": rebal_date,
            "stocks": ", ".join(top_stocks[:5]) + "..." if len(top_stocks) > 5 else ", ".join(top_stocks),
            "period_return": round((period_equity.iloc[-1] / period_equity.iloc[0] - 1) * 100, 2),
        })

    equity = pd.Series(equity_points).sort_index()

    # Metrics
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    cagr  = (equity.iloc[-1] / initial_capital) ** (1 / years) - 1 if years > 0 else 0

    daily = equity.resample("D").last().ffill().pct_change().dropna()
    excess = daily - RISK_FREE_RATE / TRADING_DAYS
    sharpe = excess.mean() / excess.std() * np.sqrt(TRADING_DAYS) if excess.std() > 0 else 0

    dd = (equity - equity.cummax()) / equity.cummax()

    metrics = {
        "strategy":     f"Momentum Top-{top_n}",
        "total_return": round((equity.iloc[-1] / initial_capital - 1) * 100, 2),
        "cagr":         round(cagr * 100, 2),
        "sharpe":       round(sharpe, 3),
        "max_drawdown": round(dd.min() * 100, 2),
        "rebalances":   len(holdings_log),
        "final_value":  round(equity.iloc[-1], 2),
    }

    return metrics, pd.DataFrame(holdings_log), equity
