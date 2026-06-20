"""
Daily signal generator: produces BUY / SELL / HOLD with entry, stop-loss, and target
for every stock in the universe.

Scoring model (range -100 to +100):
  Each indicator votes independently. Score > 40 = BUY, < -40 = SELL, else HOLD.

Stop-loss  : entry - 2 × ATR(14)          [volatility-adaptive]
Target     : entry + 3 × ATR(14)          [R:R = 1.5]
Confidence : abs(score) mapped to 0-100%
"""

import sys
import logging
from pathlib import Path
from datetime import date

import pandas as pd
from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.data.downloader import load_symbol
from src.data.universe import load_universe
from src.analysis.indicators import add_all_indicators

log = logging.getLogger(__name__)

# ── Scoring weights ────────────────────────────────────────────────────────────
# Positive = bullish vote, negative = bearish vote

def _score_row(r: dict) -> tuple[int, list[str]]:
    """
    Score a single stock's latest indicator snapshot.
    Returns (score, list_of_reasons).
    """
    score = 0
    reasons = []

    # 1. Trend: price vs EMA 200
    if r["close"] > r["ema_200"]:
        score += 20
        reasons.append("Price above EMA200 (uptrend)")
    else:
        score -= 20
        reasons.append("Price below EMA200 (downtrend)")

    # 2. Short-term trend: EMA20 vs EMA50
    if r["ema_20"] > r["ema_50"]:
        score += 15
        reasons.append("EMA20 > EMA50 (short-term bullish)")
    else:
        score -= 15
        reasons.append("EMA20 < EMA50 (short-term bearish)")

    # 3. Momentum: MACD vs signal
    if r["macd"] > r["macd_signal"] and r["macd_hist"] > 0:
        score += 15
        reasons.append("MACD above signal (momentum positive)")
    elif r["macd"] < r["macd_signal"] and r["macd_hist"] < 0:
        score -= 15
        reasons.append("MACD below signal (momentum negative)")

    # 4. RSI zone
    rsi = r["rsi_14"]
    if rsi < 30:
        score += 20
        reasons.append(f"RSI {rsi:.0f} — deeply oversold (strong bounce candidate)")
    elif rsi < 40:
        score += 10
        reasons.append(f"RSI {rsi:.0f} — oversold")
    elif rsi > 75:
        score -= 20
        reasons.append(f"RSI {rsi:.0f} — overbought (risk of pullback)")
    elif rsi > 65:
        score -= 10
        reasons.append(f"RSI {rsi:.0f} — approaching overbought")

    # 5. Bollinger Band position
    bb = r["bb_pct"]
    if bb < 0.1:
        score += 10
        reasons.append("Near lower Bollinger Band (oversold)")
    elif bb > 0.9:
        score -= 10
        reasons.append("Near upper Bollinger Band (overbought)")

    # 6. 52-week position
    w52 = r["52w_pct"]
    if w52 > 0.95:
        score += 10
        reasons.append("Within 5% of 52-week high (breakout zone)")
    elif w52 < 0.10:
        score -= 5
        reasons.append("Near 52-week low (avoid unless oversold reversal)")

    # 7. Volume confirmation
    if r["vol_ratio"] > 1.5:
        if score > 0:
            score += 5
            reasons.append(f"Volume {r['vol_ratio']:.1f}x avg (confirms bullish move)")
        else:
            score -= 5
            reasons.append(f"Volume {r['vol_ratio']:.1f}x avg (confirms bearish move)")

    return score, reasons


def _classify(score: int) -> str:
    if score >= 40:
        return "BUY"
    elif score <= -40:
        return "SELL"
    return "HOLD"


def _compute_targets(close: float, atr: float) -> dict:
    stop_loss = round(close - 2 * atr, 2)
    target    = round(close + 3 * atr, 2)
    risk_pct  = round((close - stop_loss) / close * 100, 2)
    reward_pct = round((target - close) / close * 100, 2)
    rr        = round(reward_pct / risk_pct, 2) if risk_pct > 0 else 0
    return {
        "entry":      round(close, 2),
        "stop_loss":  stop_loss,
        "target":     target,
        "risk_pct":   risk_pct,
        "reward_pct": reward_pct,
        "rr_ratio":   rr,
    }


def generate_signal_for_stock(yf_symbol: str, nse_symbol: str, company: str, sector: str) -> dict | None:
    """Compute signal for a single stock. Returns None if data is insufficient."""
    try:
        df = load_symbol(yf_symbol)
        if len(df) < 260:
            return None
        df = add_all_indicators(df)
        latest = df.iloc[-1].to_dict()

        # Skip if key indicators are NaN
        if pd.isna(latest.get("rsi_14")) or pd.isna(latest.get("ema_200")) or pd.isna(latest.get("atr_14")):
            return None

        score, reasons = _score_row(latest)
        signal = _classify(score)
        confidence = min(100, int(abs(score) / 75 * 100))
        targets = _compute_targets(latest["close"], latest["atr_14"])

        return {
            "date":        str(pd.Timestamp(latest["date"]).date()),
            "symbol":      nse_symbol,
            "yf_symbol":   yf_symbol,
            "company":     company,
            "sector":      sector,
            "close":       round(latest["close"], 2),
            "signal":      signal,
            "score":       score,
            "confidence":  confidence,
            **targets,
            "rsi_14":      round(latest["rsi_14"], 1),
            "ema_trend":   "ABOVE" if latest["close"] > latest["ema_200"] else "BELOW",
            "macd_trend":  "BULL" if latest["macd"] > latest["macd_signal"] else "BEAR",
            "bb_pct":      round(latest["bb_pct"], 3),
            "vol_ratio":   round(latest["vol_ratio"], 2),
            "52w_pct":     round(latest["52w_pct"] * 100, 1),
            "atr_14":      round(latest["atr_14"], 2),
            "reasons":     " | ".join(reasons),
        }
    except Exception as e:
        log.debug(f"Skipping {yf_symbol}: {e}")
        return None


def generate_all_signals(
    index: str = "nifty500",
    min_rows: int = 260,
) -> pd.DataFrame:
    """
    Generate signals for all stocks in the universe.
    Returns a DataFrame sorted by score descending (best BUY candidates first).
    """
    universe = load_universe(index)
    results = []

    for _, row in tqdm(universe.iterrows(), total=len(universe), desc=f"Generating signals ({index})"):
        sig = generate_signal_for_stock(
            row["yf_symbol"], row["symbol"], row["company_name"], row["sector"]
        )
        if sig:
            results.append(sig)

    if not results:
        return pd.DataFrame()

    df = pd.DataFrame(results)
    df = df.sort_values("score", ascending=False).reset_index(drop=True)
    return df


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SIGNALS_DIR  = _PROJECT_ROOT / "data" / "signals"


def save_signals(df: pd.DataFrame, out_dir: str | None = None) -> str:
    """Save signals to a dated CSV and overwrite latest.csv."""
    out = Path(out_dir) if out_dir else _SIGNALS_DIR
    out.mkdir(parents=True, exist_ok=True)

    today = date.today().strftime("%Y-%m-%d")
    dated_path  = out / f"signals_{today}.csv"
    latest_path = out / "latest.csv"

    df.to_csv(dated_path,  index=False)
    df.to_csv(latest_path, index=False)

    return str(dated_path)


def load_latest_signals(out_dir: str | None = None) -> pd.DataFrame:
    path = (Path(out_dir) if out_dir else _SIGNALS_DIR) / "latest.csv"
    if not path.exists():
        raise FileNotFoundError("No signals found. Run generate_all_signals() first.")
    return pd.read_csv(path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)

    print("Generating signals for Nifty 500...\n")
    df = generate_all_signals("nifty500")

    # Save
    path = save_signals(df)
    print(f"Saved to: {path}\n")

    # Summary
    counts = df["signal"].value_counts()
    print("=== SIGNAL SUMMARY ===")
    for sig, n in counts.items():
        print(f"  {sig:5}: {n} stocks")

    print("\n=== TOP 10 BUY CANDIDATES ===")
    buys = df[df["signal"] == "BUY"].head(10)
    print(buys[["symbol", "company", "sector", "close", "score", "confidence",
                "entry", "stop_loss", "target", "rr_ratio", "rsi_14", "52w_pct"]].to_string(index=False))

    print("\n=== TOP 5 SELL / AVOID ===")
    sells = df[df["signal"] == "SELL"].tail(5)
    print(sells[["symbol", "company", "sector", "close", "score", "rsi_14", "reasons"]].to_string(index=False))

    print("\n=== SAMPLE: RELIANCE.NS ===")
    rel = df[df["symbol"] == "RELIANCE"]
    if not rel.empty:
        r = rel.iloc[0]
        print(f"  Signal    : {r['signal']} (score {r['score']}, confidence {r['confidence']}%)")
        print(f"  Entry     : ₹{r['entry']}")
        print(f"  Stop Loss : ₹{r['stop_loss']} (-{r['risk_pct']}%)")
        print(f"  Target    : ₹{r['target']} (+{r['reward_pct']}%)")
        print(f"  R:R Ratio : {r['rr_ratio']}")
        print(f"  Reasons   : {r['reasons']}")
