"""
EMA Crossover Strategy
Buy : EMA20 crosses above EMA50 (golden cross)
Sell: EMA20 crosses below EMA50 (death cross)
"""

import pandas as pd
from src.analysis.indicators import add_trend_indicators


def generate_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)
    if "ema_20" not in df.columns:
        df = add_trend_indicators(df)

    prev_ema20 = df["ema_20"].shift(1)
    prev_ema50 = df["ema_50"].shift(1)

    bullish_cross = (prev_ema20 <= prev_ema50) & (df["ema_20"] > df["ema_50"])
    bearish_cross = (prev_ema20 >= prev_ema50) & (df["ema_20"] < df["ema_50"])

    df["signal"] = 0
    df.loc[bullish_cross, "signal"] = 1
    df.loc[bearish_cross, "signal"] = -1
    df.attrs["risk_profile"] = "trend"
    return df
