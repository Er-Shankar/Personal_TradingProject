"""
SuperTrend Strategy (7, 3)
Buy : SuperTrend direction flips from downtrend (-1) to uptrend (1)
Sell: Direction flips from uptrend (1) to downtrend (-1)
Most widely used swing-trade indicator on NSE — self-reinforcing on liquid stocks.
"""

import pandas as pd
from src.analysis.indicators import add_supertrend


def generate_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)
    if "supertrend" not in df.columns:
        df = add_supertrend(df, period=7, multiplier=3.0)

    prev_dir = df["supertrend_dir"].shift(1)
    df["signal"] = 0
    df.loc[(prev_dir == -1) & (df["supertrend_dir"] == 1),  "signal"] = 1
    df.loc[(prev_dir ==  1) & (df["supertrend_dir"] == -1), "signal"] = -1
    df.attrs["risk_profile"] = "trend"
    return df
