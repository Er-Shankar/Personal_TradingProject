"""Event-driven long-only backtest ledger with realistic next-open execution."""

from dataclasses import dataclass
import numpy as np
import pandas as pd

TRADING_DAYS = 252
RISK_FREE_RATE = 0.06
ROUND_TRIP_COST = 0.002


@dataclass(frozen=True)
class ExecutionCosts:
    brokerage_each_side: float = 0.0005
    stt_on_sell: float = 0.001
    slippage_each_side: float = 0.0

    @property
    def entry_rate(self) -> float:
        return self.brokerage_each_side + self.slippage_each_side

    @property
    def exit_rate(self) -> float:
        return self.brokerage_each_side + self.stt_on_sell + self.slippage_each_side


RISK_PROFILES = {
    "none": {"initial_atr": None, "trailing_atr": None, "time_stop": None},
    "reversion": {"initial_atr": 2.0, "trailing_atr": None, "time_stop": 90},
    "trend": {"initial_atr": 2.0, "trailing_atr": 3.0, "time_stop": None},
    "breakout": {"initial_atr": 2.0, "trailing_atr": 3.0, "time_stop": None},
}


def _profile(df: pd.DataFrame, risk_profile: str | None) -> dict:
    name = risk_profile or df.attrs.get("risk_profile", "none")
    return RISK_PROFILES.get(name, RISK_PROFILES["none"])


def _simulate(
    df: pd.DataFrame,
    signal_col: str,
    initial_capital: float,
    costs: ExecutionCosts,
    risk_profile: str | None,
) -> tuple[pd.DataFrame, pd.Series]:
    profile = _profile(df, risk_profile)
    dates = pd.to_datetime(df["date"])
    equity = pd.Series(index=dates, dtype=float, name="equity")
    trades: list[dict] = []
    cash = float(initial_capital)
    shares = 0.0
    entry_price = entry_date = None
    entry_value = entry_fee = stop = None
    bars_held = 0
    highest_close = 0.0
    mae = mfe = 0.0

    for i, row in df.iterrows():
        date = pd.Timestamp(row["date"])
        open_, high, low, close = map(float, (row["open"], row["high"], row["low"], row["close"]))
        atr = float(row.get("atr_14", np.nan))
        prior_signal = float(df.iloc[i - 1][signal_col]) if i else 0.0
        exit_reason = None
        exit_price = None

        if shares and prior_signal == -1:
            exit_price, exit_reason = open_ * (1 - costs.slippage_each_side), "strategy_exit"
        elif shares and stop is not None:
            if open_ <= stop:
                exit_price, exit_reason = open_ * (1 - costs.slippage_each_side), "gap_stop"
            elif low <= stop:
                exit_price, exit_reason = stop, "protective_stop"
        if shares and exit_price is None and profile["time_stop"] and bars_held >= profile["time_stop"]:
            exit_price, exit_reason = open_ * (1 - costs.slippage_each_side), "time_stop"

        if shares and exit_price is not None:
            gross_value = shares * exit_price
            exit_fee = gross_value * (costs.brokerage_each_side + costs.stt_on_sell)
            cash = gross_value - exit_fee
            gross_return = (exit_price / entry_price - 1) * 100
            net_return = (cash / entry_value - 1) * 100
            trades.append({
                "entry_date": entry_date, "exit_date": date,
                "entry_price": round(entry_price, 2), "exit_price": round(exit_price, 2),
                "gross_return_pct": round(gross_return, 3), "return_pct": round(net_return, 3),
                "entry_fee": round(entry_fee, 2), "exit_fee": round(exit_fee, 2),
                "exit_reason": exit_reason, "days_held": (date - entry_date).days,
                "bars_held": bars_held, "mae_pct": round(mae * 100, 2), "mfe_pct": round(mfe * 100, 2),
                "initial_stop": round(float(entry_stop), 2) if entry_stop is not None else None,
            })
            shares = 0.0

        if not shares and prior_signal == 1 and cash > 0:
            fill = open_ * (1 + costs.slippage_each_side)
            shares = cash / (fill * (1 + costs.brokerage_each_side))
            entry_value = cash
            entry_fee = shares * fill * costs.brokerage_each_side
            entry_price, entry_date = fill, date
            bars_held, highest_close, mae, mfe = 0, close, 0.0, 0.0
            entry_stop = fill - profile["initial_atr"] * atr if profile["initial_atr"] and np.isfinite(atr) else None
            stop = entry_stop
            cash = 0.0

        if shares:
            bars_held += 1
            mae = min(mae, low / entry_price - 1)
            mfe = max(mfe, high / entry_price - 1)
            highest_close = max(highest_close, close)
            if profile["trailing_atr"] and np.isfinite(atr):
                candidate = highest_close - profile["trailing_atr"] * atr
                stop = max(stop or candidate, candidate)
            equity.loc[date] = shares * close
        else:
            equity.loc[date] = cash

    if shares:
        row = df.iloc[-1]
        exit_price = float(row["close"]) * (1 - costs.slippage_each_side)
        gross_value = shares * exit_price
        exit_fee = gross_value * (costs.brokerage_each_side + costs.stt_on_sell)
        cash = gross_value - exit_fee
        date = pd.Timestamp(row["date"])
        trades.append({
            "entry_date": entry_date, "exit_date": date, "entry_price": round(entry_price, 2),
            "exit_price": round(exit_price, 2), "gross_return_pct": round((exit_price / entry_price - 1) * 100, 3),
            "return_pct": round((cash / entry_value - 1) * 100, 3), "entry_fee": round(entry_fee, 2),
            "exit_fee": round(exit_fee, 2), "exit_reason": "end_of_data",
            "days_held": (date - entry_date).days, "bars_held": bars_held,
            "mae_pct": round(mae * 100, 2), "mfe_pct": round(mfe * 100, 2),
            "initial_stop": round(float(entry_stop), 2) if entry_stop is not None else None,
        })
        equity.iloc[-1] = cash

    return pd.DataFrame(trades), equity


def _compute_metrics(trades: pd.DataFrame, equity: pd.Series, initial_capital: float) -> dict:
    if trades.empty or len(equity) < 2:
        return {"error": "No trades generated"}
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1 / 365.25)
    final = float(equity.iloc[-1])
    returns = equity.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    excess = returns - RISK_FREE_RATE / TRADING_DAYS
    sharpe = excess.mean() / excess.std() * np.sqrt(TRADING_DAYS) if excess.std() > 0 else 0.0
    dd = equity / equity.cummax() - 1
    rets = trades["return_pct"]
    winners, losers = rets[rets > 0], rets[rets <= 0]
    gross_profit, gross_loss = winners.sum(), abs(losers.sum())
    return {
        "total_trades": len(trades), "win_rate": round((rets > 0).mean() * 100, 1),
        "cagr": round(((final / initial_capital) ** (1 / years) - 1) * 100, 2),
        "sharpe": round(float(sharpe), 3), "max_drawdown": round(float(dd.min() * 100), 2),
        "profit_factor": round(float(gross_profit / gross_loss), 2) if gross_loss else float("inf"),
        "avg_return": round(float(rets.mean()), 2), "expectancy": round(float(rets.mean()), 2),
        "avg_days_held": round(float(trades["days_held"].mean()), 1),
        "total_return": round((final / initial_capital - 1) * 100, 2), "final_value": round(final, 2),
        "gross_total_return": round((np.prod(1 + trades["gross_return_pct"] / 100) - 1) * 100, 2),
        "total_costs": round(float(trades["entry_fee"].sum() + trades["exit_fee"].sum()), 2),
    }


def run_backtest(df, signal_col="signal", initial_capital=100_000, costs=None, risk_profile=None):
    data = df.copy().sort_values("date").reset_index(drop=True)
    data.attrs.update(df.attrs)
    data["date"] = pd.to_datetime(data["date"])
    trades, equity = _simulate(data, signal_col, initial_capital, costs or ExecutionCosts(), risk_profile)
    return _compute_metrics(trades, equity, initial_capital), trades, equity


def compare_to_buyhold(df: pd.DataFrame, initial_capital: float = 100_000) -> dict:
    data = df.copy().sort_values("date")
    prices = data.set_index(pd.to_datetime(data["date"]))["close"]
    equity = prices / prices.iloc[0] * initial_capital
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1 / 365.25)
    returns = equity.pct_change().dropna()
    excess = returns - RISK_FREE_RATE / TRADING_DAYS
    return {"cagr": round(((equity.iloc[-1] / initial_capital) ** (1 / years) - 1) * 100, 2),
            "sharpe": round(float(excess.mean() / excess.std() * np.sqrt(TRADING_DAYS)), 3),
            "max_drawdown": round(float((equity / equity.cummax() - 1).min() * 100), 2),
            "total_return": round(float((equity.iloc[-1] / initial_capital - 1) * 100), 2)}
