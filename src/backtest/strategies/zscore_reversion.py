"""
Z-Score Mean Reversion
Buy : Z-score of close drops below -2.0 (price is 2 std devs below its 20-day mean)
Sell: Z-score crosses back above 0.0 (price has mean-reverted)
Works best on Nifty 50 large-caps with established price ranges.
"""

import pandas as pd
from src.analysis.indicators import add_zscore

ENTRY_Z = -2.0   # buy when price is this many std devs below mean
EXIT_Z  =  0.0   # sell when price returns to mean


def generate_signals(df: pd.DataFrame, period: int = 20) -> pd.DataFrame:
    df = df.copy().sort_values("date").reset_index(drop=True)

    if f"zscore_{period}" not in df.columns:
        df = add_zscore(df, period=period)

    z = df[f"zscore_{period}"]
    df["signal"] = 0
    df.loc[z <= ENTRY_Z, "signal"] = 1   # deeply oversold → buy
    df.loc[z >= EXIT_Z,  "signal"] = -1  # returned to mean → sell
    # If both fire same bar (z == exactly 0 at entry), exit wins
    df.loc[(z <= ENTRY_Z) & (z >= EXIT_Z), "signal"] = -1
    df.attrs["risk_profile"] = "reversion"
    return df
