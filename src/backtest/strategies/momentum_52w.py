"""
52-Week High Momentum
Buy : Stock enters top 10% of its 52-week range (52w_pct >= 0.90)
      — documented alpha factor in Indian equity research (nearness-to-high effect)
Sell: Stock drops below 70% of 52-week range OR falls under EMA50 (trend break)
"""

import pandas as pd
from src.analysis.indicators import add_52w_stats, add_trend_indicators

ENTRY_PCT = 0.90   # top 10% of 52W range
EXIT_PCT  = 0.70   # dropped to bottom 30%


def generate_signals(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)

    if "52w_pct" not in df.columns:
        df = add_52w_stats(df)
    if "ema_50" not in df.columns:
        df = add_trend_indicators(df)

    near_high  = df["52w_pct"] >= ENTRY_PCT
    fallen     = df["52w_pct"] < EXIT_PCT
    below_ema  = df["close"] < df["ema_50"]

    df["signal"] = 0
    df.loc[near_high, "signal"] = 1
    df.loc[fallen | below_ema, "signal"] = -1
    # Exit takes priority if both conditions fire (e.g., at 52W high but below EMA50)
    df.loc[near_high & (fallen | below_ema), "signal"] = -1
    df.attrs["risk_profile"] = "breakout"
    return df
