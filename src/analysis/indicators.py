"""
Compute technical indicators on OHLCV DataFrames.
All functions take a DataFrame with columns [date, open, high, low, close, volume]
and return the same DataFrame with indicator columns appended.
Uses pure-pandas/numpy implementations for maximum compatibility.
"""

import numpy as np
import pandas as pd


# ── Trend ──────────────────────────────────────────────────────────────────────

def ema(df: pd.DataFrame, period: int, col: str = "close") -> pd.DataFrame:
    df = df.copy()
    df[f"ema_{period}"] = df[col].ewm(span=period, adjust=False).mean()
    return df


def add_trend_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """EMA 20, 50, 200 and MACD(12,26,9)."""
    df = df.copy()
    df["ema_20"]  = df["close"].ewm(span=20,  adjust=False).mean()
    df["ema_50"]  = df["close"].ewm(span=50,  adjust=False).mean()
    df["ema_200"] = df["close"].ewm(span=200, adjust=False).mean()

    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()
    df["macd"]        = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"]   = df["macd"] - df["macd_signal"]
    return df


# ── Momentum ───────────────────────────────────────────────────────────────────

def add_rsi(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    df = df.copy()
    delta = df["close"].diff()
    gain  = delta.clip(lower=0)
    loss  = (-delta).clip(lower=0)
    avg_gain = gain.ewm(com=period - 1, adjust=False).mean()
    avg_loss = loss.ewm(com=period - 1, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df[f"rsi_{period}"] = 100 - (100 / (1 + rs))
    return df


def add_stochastic(df: pd.DataFrame, k_period: int = 14, d_period: int = 3) -> pd.DataFrame:
    df = df.copy()
    lowest_low   = df["low"].rolling(k_period).min()
    highest_high = df["high"].rolling(k_period).max()
    df["stoch_k"] = 100 * (df["close"] - lowest_low) / (highest_high - lowest_low).replace(0, np.nan)
    df["stoch_d"] = df["stoch_k"].rolling(d_period).mean()
    return df


def add_roc(df: pd.DataFrame, period: int = 10) -> pd.DataFrame:
    """Rate of Change — % price change over N days."""
    df = df.copy()
    df[f"roc_{period}"] = df["close"].pct_change(periods=period) * 100
    return df


# ── Volatility ─────────────────────────────────────────────────────────────────

def add_bollinger_bands(df: pd.DataFrame, period: int = 20, std: float = 2.0) -> pd.DataFrame:
    df = df.copy()
    mid = df["close"].rolling(period).mean()
    sd  = df["close"].rolling(period).std()
    df["bb_mid"]   = mid
    df["bb_upper"] = mid + std * sd
    df["bb_lower"] = mid - std * sd
    df["bb_width"] = (df["bb_upper"] - df["bb_lower"]) / df["bb_mid"]
    df["bb_pct"]   = (df["close"] - df["bb_lower"]) / (df["bb_upper"] - df["bb_lower"])
    return df


def add_atr(df: pd.DataFrame, period: int = 14) -> pd.DataFrame:
    """Average True Range — measures daily volatility in price terms."""
    df = df.copy()
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_close).abs(),
        (df["low"]  - prev_close).abs(),
    ], axis=1).max(axis=1)
    df[f"atr_{period}"] = tr.ewm(com=period - 1, adjust=False).mean()
    return df


# ── Volume ─────────────────────────────────────────────────────────────────────

def add_volume_indicators(df: pd.DataFrame, period: int = 20) -> pd.DataFrame:
    df = df.copy()
    df["vol_ma"]    = df["volume"].rolling(period).mean()
    df["vol_ratio"] = df["volume"] / df["vol_ma"]

    # On-Balance Volume
    obv = (np.sign(df["close"].diff()) * df["volume"]).fillna(0).cumsum()
    df["obv"] = obv
    return df


# ── 52-week stats ──────────────────────────────────────────────────────────────

def add_52w_stats(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["52w_high"] = df["high"].rolling(252).max()
    df["52w_low"]  = df["low"].rolling(252).min()
    df["52w_pct"]  = (df["close"] - df["52w_low"]) / (df["52w_high"] - df["52w_low"])
    return df


# ── All-in-one ─────────────────────────────────────────────────────────────────

def add_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute the full indicator set on a single stock's OHLCV DataFrame."""
    df = add_trend_indicators(df)
    df = add_rsi(df, period=14)
    df = add_stochastic(df)
    df = add_roc(df, period=10)
    df = add_bollinger_bands(df)
    df = add_atr(df, period=14)
    df = add_volume_indicators(df)
    df = add_52w_stats(df)
    return df


if __name__ == "__main__":
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from src.data.downloader import load_symbol

    print("Loading RELIANCE.NS...")
    df = load_symbol("RELIANCE.NS")
    df = add_all_indicators(df)

    # Validation
    expected_cols = [
        "ema_20", "ema_50", "ema_200",
        "macd", "macd_signal", "macd_hist",
        "rsi_14",
        "stoch_k", "stoch_d",
        "roc_10",
        "bb_mid", "bb_upper", "bb_lower", "bb_width", "bb_pct",
        "atr_14",
        "vol_ma", "vol_ratio", "obv",
        "52w_high", "52w_low", "52w_pct",
    ]
    missing = [c for c in expected_cols if c not in df.columns]
    print(f"Expected indicator columns: {len(expected_cols)}")
    print(f"Missing: {missing if missing else 'None — all present'}")
    print(f"Total columns: {len(df.columns)} ({list(df.columns)})")

    # Spot-check latest values
    latest = df.iloc[-1]
    print(f"\n=== RELIANCE.NS latest values ({latest['date'].date()}) ===")
    print(f"  Close      : ₹{latest['close']:.2f}")
    print(f"  EMA 20/50/200: {latest['ema_20']:.2f} / {latest['ema_50']:.2f} / {latest['ema_200']:.2f}")
    print(f"  RSI(14)    : {latest['rsi_14']:.1f}")
    print(f"  MACD / Sig : {latest['macd']:.2f} / {latest['macd_signal']:.2f}")
    print(f"  BB %       : {latest['bb_pct']:.2f}  (0=at lower, 1=at upper)")
    print(f"  ATR(14)    : {latest['atr_14']:.2f}")
    print(f"  Volume ratio: {latest['vol_ratio']:.2f}x 20d avg")
    print(f"  52w pos    : {latest['52w_pct']:.1%}  (0=52w low, 1=52w high)")

    # NaN check — first 200 rows will have NaNs for EMA200, that's expected
    nan_counts = df[expected_cols].isnull().sum()
    print(f"\n=== NaN counts (first 200 rows expected for long-period indicators) ===")
    print(nan_counts[nan_counts > 0].to_string())
