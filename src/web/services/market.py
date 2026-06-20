"""
Market data service — loads and caches signals, universe, Nifty data.
Uses a simple module-level TTL cache (1-hour expiry).
"""

import time
import logging
from pathlib import Path

import pandas as pd
import numpy as np

log = logging.getLogger(__name__)

_ROOT = Path(__file__).resolve().parents[3]
_CACHE = {}
_TTL   = 3600  # seconds


def _cached(key, loader_fn):
    now = time.time()
    if key in _CACHE and now - _CACHE[key]["ts"] < _TTL:
        return _CACHE[key]["data"]
    data = loader_fn()
    _CACHE[key] = {"data": data, "ts": now}
    return data


# ── Public loaders ─────────────────────────────────────────────────────────────

def get_universe(index: str = "nifty500") -> pd.DataFrame:
    from src.data.universe import fetch_universe
    return _cached(f"universe_{index}", lambda: fetch_universe(index))


def get_signals() -> pd.DataFrame:
    def _load():
        try:
            from src.signals.generator import load_latest_signals
            return load_latest_signals()
        except FileNotFoundError:
            return pd.DataFrame()
    return _cached("signals", _load)


def get_nifty(years: int = 2) -> pd.DataFrame:
    def _load():
        from src.data.downloader import load_symbol
        df = load_symbol("^NSEI")
        df["date"] = pd.to_datetime(df["date"])
        cutoff = pd.Timestamp.today() - pd.DateOffset(years=years)
        return df[df["date"] >= cutoff].reset_index(drop=True)
    return _cached(f"nifty_{years}y", _load)


def get_stock_df(yf_symbol: str) -> pd.DataFrame:
    def _load():
        from src.data.downloader import load_symbol
        from src.analysis.indicators import add_all_indicators
        df = load_symbol(yf_symbol)
        df["date"] = pd.to_datetime(df["date"])
        return add_all_indicators(df)
    return _cached(f"stock_{yf_symbol}", _load)


def get_overview_data() -> dict:
    """All data needed by the Command Center page."""
    signals = get_signals()
    nifty   = get_nifty(years=1)

    n_buy  = n_sell = n_hold = 0
    top_buys = top_sells = pd.DataFrame()
    sector_data = []
    breadth = 0.0
    data_date = "N/A"

    if not signals.empty:
        n_buy   = int((signals["signal"] == "BUY").sum())
        n_sell  = int((signals["signal"] == "SELL").sum())
        n_hold  = int((signals["signal"] == "HOLD").sum())
        breadth = round(float((signals["ema_trend"] == "ABOVE").sum() / len(signals) * 100), 1)
        data_date = signals["date"].iloc[0] if "date" in signals.columns else "N/A"

        top_buys  = (signals[signals["signal"] == "BUY"]
                     .head(15)[["symbol","company","sector","close","score",
                                "confidence","entry","stop_loss","target","rr_ratio","rsi_14"]])
        top_sells = (signals[signals["signal"] == "SELL"]
                     .head(10)[["symbol","company","sector","close","score","rsi_14","ema_trend"]])

        if "sector" in signals.columns:
            sg = signals.groupby("sector").agg(
                count=("symbol","count"),
                avg_score=("score","mean"),
                buy=("signal", lambda x: (x == "BUY").sum()),
                sell=("signal", lambda x: (x == "SELL").sum()),
            ).reset_index()
            sector_data = sg.to_dict(orient="records")

    nifty_chg = 0.0
    nifty_close = 0.0
    if len(nifty) >= 2:
        nifty_close = float(nifty["close"].iloc[-1])
        nifty_chg   = float((nifty["close"].iloc[-1] - nifty["close"].iloc[-2]) / nifty["close"].iloc[-2] * 100)

    return dict(
        nifty_close=f"{nifty_close:,.0f}",
        nifty_chg=f"{nifty_chg:+.2f}%",
        nifty_chg_class="text-success" if nifty_chg >= 0 else "text-danger",
        n_buy=n_buy, n_sell=n_sell, n_hold=n_hold,
        breadth=breadth,
        breadth_class="text-success" if breadth > 50 else "text-danger",
        top_buys=top_buys.to_dict(orient="records") if not top_buys.empty else [],
        top_sells=top_sells.to_dict(orient="records") if not top_sells.empty else [],
        sector_data=sector_data,
        data_date=str(data_date),
        total_stocks=n_buy + n_sell + n_hold,
    )


def get_data_health() -> dict:
    """Summary of data coverage and freshness."""
    from src.data.downloader import get_download_status
    universe = get_universe("nifty500")
    status   = get_download_status(universe["yf_symbol"].tolist())

    total    = len(status)
    ok       = int((status["rows"] > 0).sum()) if "rows" in status.columns else 0
    missing  = total - ok

    last_date = "N/A"
    if "last_date" in status.columns:
        valid = status["last_date"].dropna()
        if not valid.empty:
            last_date = str(valid.max())

    signals = get_signals()
    signal_date = signals["date"].iloc[0] if not signals.empty and "date" in signals.columns else "N/A"

    return dict(
        total=total, ok=ok, missing=missing,
        last_date=last_date, signal_date=str(signal_date),
        status_df=status,
    )
