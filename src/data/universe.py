"""
Fetch and manage the list of NSE stocks we track.
Primary source: NSE official index CSVs (Nifty 50, Nifty 500, etc.)
"""

import os
import urllib.request
import pandas as pd
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "universe"

NSE_INDEX_URLS = {
    "nifty50":  "https://archives.nseindia.com/content/indices/ind_nifty50list.csv",
    "nifty100": "https://archives.nseindia.com/content/indices/ind_nifty100list.csv",
    "nifty200": "https://archives.nseindia.com/content/indices/ind_nifty200list.csv",
    "nifty500": "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
}

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}


def _fetch_nse_index(index_name: str) -> pd.DataFrame:
    url = NSE_INDEX_URLS[index_name]
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        content = resp.read().decode("utf-8")
    from io import StringIO
    df = pd.read_csv(StringIO(content))
    df.columns = df.columns.str.strip()
    return df


def fetch_universe(index: str = "nifty500", force_refresh: bool = False) -> pd.DataFrame:
    """
    Returns a DataFrame with columns: symbol, yf_symbol, company_name, sector, isin
    Downloads from NSE if not cached or force_refresh=True.
    """
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = DATA_DIR / f"{index}.csv"

    if cache_path.exists() and not force_refresh:
        return pd.read_csv(cache_path)

    raw = _fetch_nse_index(index)

    # NSE CSV columns vary slightly; normalise
    col_map = {
        "Symbol": "symbol",
        "Company Name": "company_name",
        "Industry": "sector",
        "ISIN Code": "isin",
    }
    df = raw.rename(columns=col_map)[list(col_map.values())].copy()
    df["symbol"] = df["symbol"].str.strip()
    df["yf_symbol"] = df["symbol"] + ".NS"
    df = df[["symbol", "yf_symbol", "company_name", "sector", "isin"]].reset_index(drop=True)

    df.to_csv(cache_path, index=False)
    return df


def load_universe(index: str = "nifty500") -> pd.DataFrame:
    """Load cached universe; raise if not yet fetched."""
    cache_path = DATA_DIR / f"{index}.csv"
    if not cache_path.exists():
        raise FileNotFoundError(f"Universe not cached. Run fetch_universe('{index}') first.")
    return pd.read_csv(cache_path)


if __name__ == "__main__":
    for idx in ["nifty50", "nifty500"]:
        df = fetch_universe(idx, force_refresh=True)
        print(f"\n{idx}: {len(df)} stocks")
        print(df.head(3).to_string())
        print(f"Sectors: {df['sector'].nunique()} unique")
