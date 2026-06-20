"""
RSI Mean Reversion Strategy
Buy : RSI drops below oversold threshold (default 35)
Sell: RSI rises above overbought threshold (default 65)
"""

import pandas as pd
from src.analysis.indicators import add_rsi


def generate_signals(
    df: pd.DataFrame,
    oversold: float = 35,
    overbought: float = 65,
    rsi_period: int = 14,
) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)
    col = f"rsi_{rsi_period}"
    if col not in df.columns:
        df = add_rsi(df, period=rsi_period)

    rsi = df[col]
    prev_rsi = rsi.shift(1)

    # Signal fires on the cross, not while already in zone
    buy_signal  = (prev_rsi >= oversold) & (rsi < oversold)
    sell_signal = (prev_rsi <= overbought) & (rsi > overbought)

    df["signal"] = 0
    df.loc[buy_signal,  "signal"] = 1
    df.loc[sell_signal, "signal"] = -1
    df.attrs["risk_profile"] = "reversion"
    return df
