"""
Daily refresh: fetch yesterday's OHLCV for all Nifty 500 stocks.
Run this every weekday after 6:30 PM IST (market closes at 3:30 PM IST).
Also handles GitHub Actions automated runs.
"""

import sys
import time
import logging
from pathlib import Path
from datetime import date, timedelta

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.data.universe import fetch_universe
from src.data.downloader import download_historical, get_download_status, load_symbol, _parquet_path

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

INDEX = "nifty500"
INDICES = ["^NSEI", "^BSESN"]   # Nifty 50 and Sensex


def _last_stored_date(yf_symbol: str) -> date | None:
    path = _parquet_path(yf_symbol)
    if not path.exists():
        return None
    import pandas as pd
    df = load_symbol(yf_symbol)
    if df.empty:
        return None
    return df["date"].max().date()


def run_refresh(force_full: bool = False) -> dict:
    """
    Incrementally update each stock from its last stored date to today.
    Returns summary dict.
    """
    log.info("Loading universe...")
    # Refresh universe list weekly (picks up new IPOs)
    universe = fetch_universe(INDEX, force_refresh=True)
    yf_symbols = universe["yf_symbol"].tolist()
    # Always include indices alongside stocks
    yf_symbols = yf_symbols + INDICES
    log.info(f"Universe: {len(yf_symbols)} stocks + {len(INDICES)} indices")

    today = date.today()
    yesterday = today - timedelta(days=1)

    if force_full:
        # Redownload everything from the beginning
        symbols_to_update = yf_symbols
        start_date = "2008-01-01"
        log.info("Force full refresh requested")
    else:
        # Only update stocks that are behind
        symbols_to_update = []
        start_dates = {}
        for sym in yf_symbols:
            last = _last_stored_date(sym)
            if last is None or last < yesterday:
                fetch_from = str((last + timedelta(days=1)) if last else date(2008, 1, 1))
                symbols_to_update.append(sym)
                start_dates[sym] = fetch_from

        if not symbols_to_update:
            log.info("All stocks already up to date.")
            return {"updated": 0, "up_to_date": len(yf_symbols), "failed": 0}

        log.info(f"Stocks needing update: {len(symbols_to_update)}")

    t0 = time.time()

    if force_full:
        results = download_historical(yf_symbols, start=start_date, show_progress=True)
    else:
        # Group by start date to minimise API calls (most will share the same start date)
        from collections import defaultdict
        groups: dict[str, list[str]] = defaultdict(list)
        for sym in symbols_to_update:
            groups[start_dates[sym]].append(sym)

        results = {}
        for start, syms in groups.items():
            log.info(f"Updating {len(syms)} stocks from {start}...")
            batch_results = download_historical(syms, start=start, show_progress=True)
            results.update(batch_results)

    elapsed = time.time() - t0
    updated = sum(1 for v in results.values() if v > 0)
    failed = sum(1 for v in results.values() if v == 0)

    log.info(f"Refresh complete in {elapsed:.1f}s — updated: {updated}, failed: {failed}")

    status = get_download_status(yf_symbols)
    ok = status[status["status"] == "ok"]
    if not ok.empty:
        log.info(f"Latest data date: {ok['end'].max()}")

    return {"updated": updated, "failed": failed, "elapsed_s": elapsed}


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--force-full", action="store_true", help="Re-download all data from scratch")
    args = parser.parse_args()

    summary = run_refresh(force_full=args.force_full)
    print("\n=== REFRESH SUMMARY ===")
    for k, v in summary.items():
        print(f"  {k}: {v}")
