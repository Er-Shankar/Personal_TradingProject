"""
Download and store OHLCV data for Indian stocks using yfinance.
Each stock is stored as a separate Parquet file: data/raw/<SYMBOL>.parquet
"""

import time
import logging
from pathlib import Path
from datetime import date, timedelta

import pandas as pd
import yfinance as yf
from tqdm import tqdm

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
HISTORICAL_START = "2008-01-01"
BATCH_SIZE = 50       # stocks per yfinance batch call
BATCH_DELAY = 2.0     # seconds between batches to avoid rate limits

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def _parquet_path(symbol: str) -> Path:
    return RAW_DIR / f"{symbol}.parquet"


def _download_batch(yf_symbols: list[str], start: str, end: str) -> pd.DataFrame:
    """Download a batch of symbols and return a flat DataFrame."""
    raw = yf.download(
        yf_symbols,
        start=start,
        end=end,
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    if raw.empty:
        return pd.DataFrame()

    if len(yf_symbols) == 1:
        # Single stock: yfinance returns flat columns
        raw["symbol"] = yf_symbols[0]
        raw.index = raw.index.tz_localize(None)
        raw.columns = [c.lower() for c in raw.columns]
        return raw.reset_index().rename(columns={"Date": "date"})

    # Multi-stock: yfinance returns MultiIndex columns (field, symbol)
    frames = []
    for sym in yf_symbols:
        try:
            df = raw.xs(sym, axis=1, level=1).copy()
        except KeyError:
            continue
        df = df.dropna(how="all")
        if df.empty:
            continue
        df.index = df.index.tz_localize(None)
        df.columns = [c.lower() for c in df.columns]
        df["symbol"] = sym
        frames.append(df.reset_index().rename(columns={"Date": "date"}))

    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _save_symbol(symbol: str, df: pd.DataFrame):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    path = _parquet_path(symbol)

    if path.exists():
        existing = pd.read_parquet(path)
        df = pd.concat([existing, df]).drop_duplicates("date").sort_values("date")

    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    df.to_parquet(path, index=False)


def download_historical(
    yf_symbols: list[str],
    start: str = HISTORICAL_START,
    end: str | None = None,
    show_progress: bool = True,
) -> dict[str, int]:
    """
    Download historical OHLCV for all given yf_symbols.
    Returns dict mapping symbol → rows saved.
    """
    if end is None:
        end = str(date.today())

    batches = [yf_symbols[i:i + BATCH_SIZE] for i in range(0, len(yf_symbols), BATCH_SIZE)]
    results: dict[str, int] = {}

    iterator = tqdm(batches, desc="Downloading batches") if show_progress else batches

    for batch in iterator:
        try:
            df = _download_batch(batch, start, end)
        except Exception as e:
            log.warning(f"Batch failed: {e}")
            time.sleep(BATCH_DELAY)
            continue

        if df.empty:
            time.sleep(BATCH_DELAY)
            continue

        for sym in batch:
            sym_df = df[df["symbol"] == sym].drop(columns=["symbol"])
            if sym_df.empty:
                results[sym] = 0
                continue
            _save_symbol(sym, sym_df)
            results[sym] = len(sym_df)

        time.sleep(BATCH_DELAY)

    return results


def load_symbol(symbol: str) -> pd.DataFrame:
    """Load stored OHLCV for a single yf_symbol. Raises if not downloaded."""
    path = _parquet_path(symbol)
    if not path.exists():
        raise FileNotFoundError(f"{symbol} not found. Run download_historical() first.")
    df = pd.read_parquet(path)
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def get_download_status(yf_symbols: list[str]) -> pd.DataFrame:
    """Return a summary DataFrame showing what's stored for each symbol."""
    rows = []
    for sym in yf_symbols:
        path = _parquet_path(sym)
        if not path.exists():
            rows.append({"symbol": sym, "status": "missing", "rows": 0, "start": None, "end": None})
            continue
        df = pd.read_parquet(path, columns=["date"])
        df["date"] = pd.to_datetime(df["date"])
        rows.append({
            "symbol": sym,
            "status": "ok",
            "rows": len(df),
            "start": df["date"].min().date(),
            "end": df["date"].max().date(),
        })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    # Quick smoke-test: download 5 stocks
    test_symbols = ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS"]
    print(f"Downloading {len(test_symbols)} stocks from {HISTORICAL_START}...")
    results = download_historical(test_symbols, show_progress=True)
    print("\nDownload results:")
    for sym, rows in results.items():
        print(f"  {sym}: {rows} rows")

    print("\nValidation:")
    status = get_download_status(test_symbols)
    print(status.to_string(index=False))

    print("\nSample data (RELIANCE.NS):")
    df = load_symbol("RELIANCE.NS")
    print(df.head(3).to_string(index=False))
    print(df.tail(3).to_string(index=False))
    print(f"Total: {len(df)} rows | {df['date'].min().date()} → {df['date'].max().date()}")
