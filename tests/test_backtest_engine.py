import numpy as np
import pandas as pd

from src.backtest.engine import ExecutionCosts, run_backtest


def frame(prices, signals, lows=None):
    dates = pd.bdate_range("2024-01-01", periods=len(prices))
    return pd.DataFrame({"date": dates, "open": prices, "high": np.array(prices) + 1,
                         "low": lows if lows is not None else np.array(prices) - 1,
                         "close": prices, "volume": 1000, "atr_14": 2.0, "signal": signals})


def test_next_open_ledger_reconciles_to_recorded_trade():
    metrics, trades, equity = run_backtest(frame([100, 101, 105, 110], [1, 0, -1, 0]),
                                           costs=ExecutionCosts(0, 0, 0))
    assert trades.iloc[0].entry_price == 101
    assert trades.iloc[0].exit_price == 110
    assert abs(metrics["final_value"] - 100000 * 110 / 101) < .01
    assert abs(equity.iloc[-1] - metrics["final_value"]) < .01


def test_gap_through_stop_uses_open():
    df = frame([100, 100, 94], [1, 0, 0], lows=[99, 99, 93])
    metrics, trades, _ = run_backtest(df, costs=ExecutionCosts(0, 0, 0), risk_profile="reversion")
    assert trades.iloc[0].exit_reason == "gap_stop"
    assert trades.iloc[0].exit_price == 94


def test_idle_cash_does_not_reset():
    metrics, trades, equity = run_backtest(frame([100, 100, 120, 120, 120], [1, -1, 0, 0, 0]),
                                           costs=ExecutionCosts(0, 0, 0))
    assert equity.iloc[-1] == equity.iloc[2]
    assert metrics["final_value"] == equity.iloc[-1]
