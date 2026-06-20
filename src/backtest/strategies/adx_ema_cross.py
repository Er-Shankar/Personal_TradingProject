"""
ADX-Filtered EMA Cross
Standard EMA 20/50 crossover, but only enters when ADX >= 25 (confirmed trend).
Filters out the ~40% of false crossovers that occur in sideways/choppy markets.
"""

import pandas as pd
from src.analysis.indicators import add_trend_indicators, add_adx

ADX_THRESHOLD = 25.0


def generate_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)

    if "ema_20" not in df.columns:
        df = add_trend_indicators(df)
    if "adx_14" not in df.columns:
        df = add_adx(df, period=14)

    prev_ema20 = df["ema_20"].shift(1)
    prev_ema50 = df["ema_50"].shift(1)

    bullish_cross = (prev_ema20 <= prev_ema50) & (df["ema_20"] > df["ema_50"])
    bearish_cross = (prev_ema20 >= prev_ema50) & (df["ema_20"] < df["ema_50"])
    trending      = df["adx_14"] >= ADX_THRESHOLD

    df["signal"] = 0
    # Only enter on crossover when trend is confirmed
    df.loc[bullish_cross & trending, "signal"] = 1
    # Always exit on death cross regardless of ADX (capital preservation)
    df.loc[bearish_cross, "signal"] = -1
    df.attrs["risk_profile"] = "trend"
    return df
