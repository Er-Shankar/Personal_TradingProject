"""
Donchian Channel Breakout — Turtle Trading adaptation for NSE
Buy : Close breaks above 20-day channel high with volume confirmation (>1.2x avg)
Sell: Close breaks below 10-day channel low
"""

import pandas as pd
from src.analysis.indicators import add_donchian, add_volume_indicators


def generate_signals(
    df: pd.DataFrame,
    entry_period: int = 20,
    exit_period: int = 10,
    vol_threshold: float = 1.2,
) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)

    if "vol_ratio" not in df.columns:
        df = add_volume_indicators(df)

    # Shift by 1 to avoid look-ahead (use yesterday's channel levels)
    entry_high = df["high"].rolling(entry_period).max().shift(1)
    exit_low   = df["low"].rolling(exit_period).min().shift(1)

    breakout   = (df["close"] > entry_high) & (df["vol_ratio"] > vol_threshold)
    breakdown  = df["close"] < exit_low

    df["signal"] = 0
    df.loc[breakout,  "signal"] = 1
    df.loc[breakdown, "signal"] = -1
    df.loc[breakout & breakdown, "signal"] = -1  # exit always wins
    df.attrs["risk_profile"] = "breakout"
    return df
