"""
Screener: filter Nifty 500 stocks by technical conditions.
Runs add_all_indicators() on each stock, then applies the given filter criteria.
"""

import sys
import logging
from pathlib import Path

import pandas as pd
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.data.downloader import load_symbol
from src.data.universe import load_universe
from src.analysis.indicators import add_all_indicators

log = logging.getLogger(__name__)


# ── Built-in screener presets ──────────────────────────────────────────────────

PRESETS = {
    "rsi_oversold": {
        "desc": "RSI < 35 AND price above EMA200 (pullback in uptrend)",
        "filters": lambda r: r["rsi_14"] < 35 and r["close"] > r["ema_200"],
    },
    "rsi_overbought": {
        "desc": "RSI > 70 AND price above EMA50 (momentum)",
        "filters": lambda r: r["rsi_14"] > 70 and r["close"] > r["ema_50"],
    },
    "ema_crossover_bullish": {
        "desc": "EMA20 > EMA50 AND price > EMA200 (golden cross zone)",
        "filters": lambda r: r["ema_20"] > r["ema_50"] and r["close"] > r["ema_200"],
    },
    "breakout_52w_high": {
        "desc": "Price within 2% of 52-week high AND volume > 1.5x avg",
        "filters": lambda r: r["52w_pct"] > 0.98 and r["vol_ratio"] > 1.5,
    },
    "macd_bullish_crossover": {
        "desc": "MACD above signal AND histogram positive AND price > EMA50",
        "filters": lambda r: r["macd"] > r["macd_signal"] and r["macd_hist"] > 0 and r["close"] > r["ema_50"],
    },
    "mean_reversion": {
        "desc": "BB% < 0.1 (near lower band) AND RSI < 40 (oversold)",
        "filters": lambda r: r["bb_pct"] < 0.1 and r["rsi_14"] < 40,
    },
    "high_volume_momentum": {
        "desc": "Volume > 2x avg AND price up from 20d ago AND RSI < 70",
        "filters": lambda r: r["vol_ratio"] > 2.0 and r["roc_10"] > 5 and r["rsi_14"] < 70,
    },
}


def _compute_latest_row(yf_symbol: str, nse_symbol: str) -> dict | None:
    """Load a stock, compute indicators, return last row as dict."""
    try:
        df = load_symbol(yf_symbol)
        if len(df) < 252:
            return None
        df = add_all_indicators(df)
        row = df.iloc[-1].to_dict()
        row["yf_symbol"] = yf_symbol
        row["symbol"] = nse_symbol
        return row
    except Exception as e:
        log.debug(f"Skipping {yf_symbol}: {e}")
        return None


def screen(
    preset: str | None = None,
    custom_filter=None,
    index: str = "nifty500",
    min_rows: int = 252,
) -> pd.DataFrame:
    """
    Screen all stocks in the given index.

    Args:
        preset: name of a built-in preset from PRESETS dict
        custom_filter: callable(row_dict) → bool for custom criteria
        index: 'nifty50' or 'nifty500'
        min_rows: skip stocks with fewer historical rows (recently listed)

    Returns:
        DataFrame of matching stocks sorted by RSI ascending
    """
    if preset and custom_filter:
        raise ValueError("Provide either preset or custom_filter, not both")
    if preset:
        if preset not in PRESETS:
            raise ValueError(f"Unknown preset '{preset}'. Available: {list(PRESETS.keys())}")
        filter_fn = PRESETS[preset]["filters"]
    elif custom_filter:
        filter_fn = custom_filter
    else:
        raise ValueError("Provide preset or custom_filter")

    universe = load_universe(index)
    results = []

    for _, row in tqdm(universe.iterrows(), total=len(universe), desc=f"Screening {index}"):
        latest = _compute_latest_row(row["yf_symbol"], row["symbol"])
        if latest is None:
            continue
        try:
            if filter_fn(latest):
                results.append({
                    "symbol":      latest["symbol"],
                    "yf_symbol":   latest["yf_symbol"],
                    "company":     row["company_name"],
                    "sector":      row["sector"],
                    "close":       round(latest["close"], 2),
                    "rsi_14":      round(latest["rsi_14"], 1),
                    "ema_20":      round(latest["ema_20"], 2),
                    "ema_50":      round(latest["ema_50"], 2),
                    "ema_200":     round(latest["ema_200"], 2),
                    "macd":        round(latest["macd"], 2),
                    "bb_pct":      round(latest["bb_pct"], 3),
                    "vol_ratio":   round(latest["vol_ratio"], 2),
                    "52w_pct":     round(latest["52w_pct"], 3),
                    "atr_14":      round(latest["atr_14"], 2),
                    "date":        pd.Timestamp(latest["date"]).date(),
                })
        except Exception:
            continue

    if not results:
        return pd.DataFrame()

    df = pd.DataFrame(results).sort_values("rsi_14").reset_index(drop=True)
    return df


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    print("=== RUNNING ALL PRESETS ON NIFTY 50 (quick validation) ===\n")

    for name, meta in PRESETS.items():
        print(f"Preset: {name}")
        print(f"  Rule: {meta['desc']}")
        result = screen(preset=name, index="nifty50")
        print(f"  Matches: {len(result)} stocks")
        if not result.empty:
            print(result[["symbol", "company", "sector", "close", "rsi_14", "vol_ratio", "52w_pct"]].head(5).to_string(index=False))
        print()
