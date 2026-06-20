"""
52-Week Breakout Strategy
Buy : price closes above its 52-week high AND volume > 1.5x 20-day avg
Sell: price closes below EMA50 (trend has reversed)
"""

import pandas as pd
from src.analysis.indicators import add_trend_indicators, add_52w_stats, add_volume_indicators


def generate_signals(
    df: pd.DataFrame,
    vol_multiplier: float = 1.5,
) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)

    if "ema_50" not in df.columns:
        df = add_trend_indicators(df)
    if "52w_high" not in df.columns:
        df = add_52w_stats(df)
    if "vol_ratio" not in df.columns:
        df = add_volume_indicators(df)

    prev_close     = df["close"].shift(1)
    prev_52w_high  = df["52w_high"].shift(1)

    # Breakout: close exceeds prior 52w high with volume confirmation
    breakout   = (prev_close <= prev_52w_high) & (df["close"] > prev_52w_high) & (df["vol_ratio"] > vol_multiplier)
    # Exit: close drops below EMA50
    below_ema50 = df["close"] < df["ema_50"]

    df["signal"] = 0
    df.loc[breakout,    "signal"] = 1
    df.loc[below_ema50, "signal"] = -1

    # If both fire same day, exit wins
    df.loc[breakout & below_ema50, "signal"] = -1
    df.attrs["risk_profile"] = "breakout"
    return df
