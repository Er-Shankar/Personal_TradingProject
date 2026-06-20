"""
Daily signal generation script.
Run after daily_refresh.py (market data must be current).
Outputs:
  data/signals/signals_YYYY-MM-DD.csv  — dated archive
  data/signals/latest.csv             — overwritten every day (used by dashboard)
"""

import sys
import logging
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.signals.generator import generate_all_signals, save_signals

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def main():
    log.info("Generating signals for Nifty 500...")
    df = generate_all_signals("nifty500")

    if df.empty:
        log.error("No signals generated — check that data/raw/ is populated")
        sys.exit(1)

    path = save_signals(df)
    log.info(f"Saved {len(df)} signals to {path}")

    # Print summary to stdout (visible in GitHub Actions logs)
    counts = df["signal"].value_counts()
    print("\n=== SIGNAL SUMMARY ===")
    for sig in ["BUY", "SELL", "HOLD"]:
        n = counts.get(sig, 0)
        print(f"  {sig:5}: {n:3d} stocks")

    print("\n=== TOP 10 BUY CANDIDATES (for today) ===")
    buys = df[df["signal"] == "BUY"].head(10)
    print(buys[["symbol", "company", "sector", "close", "score",
                "entry", "stop_loss", "target", "rr_ratio", "rsi_14"]].to_string(index=False))

    print("\n=== STOCKS TO AVOID (SELL signals) ===")
    sells = df[df["signal"] == "SELL"].sort_values("score")
    print(sells[["symbol", "company", "sector", "close", "score", "rsi_14", "ema_trend"]].to_string(index=False))


if __name__ == "__main__":
    main()
