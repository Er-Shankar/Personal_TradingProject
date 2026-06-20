"""
One-time script: download full historical OHLCV (2008 → today) for all Nifty 500 stocks.
Run this once. After this, use daily_refresh.py to keep data current.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data.universe import fetch_universe
from src.data.downloader import download_historical, get_download_status, HISTORICAL_START

INDEX = "nifty500"
CHECKPOINT_FILE = Path(__file__).resolve().parent / ".initial_load_done"


def main():
    if CHECKPOINT_FILE.exists():
        print("Initial load already completed. Use daily_refresh.py to update.")
        print("To force re-download, delete scripts/.initial_load_done")
        return

    print(f"Fetching {INDEX} universe from NSE...")
    universe = fetch_universe(INDEX, force_refresh=True)
    yf_symbols = universe["yf_symbol"].tolist()
    print(f"Universe: {len(yf_symbols)} stocks\n")

    print(f"Starting historical download from {HISTORICAL_START} to today...")
    print("This will take ~5-10 minutes for 500 stocks. Grab a coffee.\n")
    t0 = time.time()

    results = download_historical(yf_symbols, start=HISTORICAL_START, show_progress=True)

    elapsed = time.time() - t0
    downloaded = sum(1 for r in results.values() if r > 0)
    failed = sum(1 for r in results.values() if r == 0)

    print(f"\nDownload complete in {elapsed/60:.1f} minutes")
    print(f"  Succeeded: {downloaded}/{len(yf_symbols)}")
    print(f"  Failed (no data): {failed}/{len(yf_symbols)}")

    # Full validation report
    print("\nValidating stored data...")
    status = get_download_status(yf_symbols)
    ok = status[status["status"] == "ok"]
    missing = status[status["status"] == "missing"]

    print(f"\nStored stocks    : {len(ok)}")
    print(f"Missing stocks   : {len(missing)}")
    if len(ok):
        print(f"Avg rows/stock   : {ok['rows'].mean():.0f}")
        print(f"Min rows/stock   : {ok['rows'].min()} ({ok.loc[ok['rows'].idxmin(), 'symbol']})")
        print(f"Earliest start   : {ok['start'].min()}")
        print(f"Latest end       : {ok['end'].max()}")

    if missing.shape[0] > 0:
        print(f"\nMissing symbols (likely delisted/renamed):")
        for sym in missing["symbol"].tolist():
            print(f"  {sym}")

    # Mark complete
    CHECKPOINT_FILE.write_text(f"Completed at {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    print("\nInitial load complete. Run daily_refresh.py each day after market close.")


if __name__ == "__main__":
    main()
