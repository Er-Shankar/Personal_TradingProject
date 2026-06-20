"""
Recommendations service — run all strategies across universe, score stocks,
return ranked list of top picks.

Composite score (0–100):
  40% backtest CAGR  (30% CAGR → 100 pts)
  25% Sharpe ratio   (1.5 Sharpe → 100 pts)
  20% current signal confidence (BUY=confidence, HOLD=30, SELL=0)
  15% alpha vs B&H   (normalised ±20pp range)

Results are cached for 2 hours per (universe, strategies, start_date) key.
"""

import importlib
import logging
import time

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

_CACHE: dict = {}
_TTL = 7200  # 2 hours

# All available strategies: display name → module path
ALL_STRATEGIES: dict[str, str] = {
    "EMA Cross":          "src.backtest.strategies.ema_cross",
    "ADX EMA Cross":      "src.backtest.strategies.adx_ema_cross",
    "SuperTrend":         "src.backtest.strategies.supertrend",
    "Mean Reversion":     "src.backtest.strategies.mean_reversion",
    "Z-Score Reversion":  "src.backtest.strategies.zscore_reversion",
    "Breakout":           "src.backtest.strategies.breakout",
    "Donchian":           "src.backtest.strategies.donchian",
    "52W Momentum":       "src.backtest.strategies.momentum_52w",
}

STRATEGY_COLORS: dict[str, str] = {
    "EMA Cross":          "#1DB954",
    "ADX EMA Cross":      "#26C6DA",
    "SuperTrend":         "#FF9800",
    "Mean Reversion":     "#4FC3F7",
    "Z-Score Reversion":  "#BA68C8",
    "Breakout":           "#FFA726",
    "Donchian":           "#EF5350",
    "52W Momentum":       "#66BB6A",
}


def _composite_score(row: dict) -> float:
    if not row.get("actionable", False):
        return 0.0
    cagr_score   = min(max(row.get("best_cagr",  0) / 30  * 100, 0), 100)
    sharpe_score = min(max(row.get("best_sharpe", 0) / 1.5 * 100, 0), 100)
    alpha        = row.get("alpha", 0)
    alpha_score  = min(max((alpha + 20) / 40 * 100, 0), 100)

    sig = row.get("signal", "HOLD")
    conf = float(row.get("confidence", 0))
    if sig == "BUY":
        signal_score = conf
    elif sig == "SELL":
        signal_score = 0.0
    else:
        signal_score = 30.0

    composite = (
        0.40 * cagr_score +
        0.25 * sharpe_score +
        0.20 * signal_score +
        0.15 * alpha_score
    )
    return round(composite, 1)


def _run_stock(
    sym_row: pd.Series,
    strategy_names: list[str],
    start_date: str,
) -> dict | None:
    """Run all selected strategies on one stock. Returns best-strategy row dict or None."""
    from src.data.downloader import load_symbol
    from src.analysis.indicators import add_all_indicators
    from src.backtest.engine import run_backtest, compare_to_buyhold

    yf_sym = sym_row["yf_symbol"]
    try:
        df = load_symbol(yf_sym)
        df = df[df["date"] >= pd.Timestamp(start_date)].reset_index(drop=True)
        if len(df) < 150:
            return None

        df = add_all_indicators(df)
        bh = compare_to_buyhold(df)

        strategy_results = []
        for name in strategy_names:
            mod_path = ALL_STRATEGIES[name]
            try:
                mod = importlib.import_module(mod_path)
                df_sig = mod.generate_signals(df.copy())
                metrics, _, _ = run_backtest(df_sig)
                if "error" in metrics:
                    continue
                strategy_results.append({
                    "strategy": name,
                    "cagr":     metrics.get("cagr", 0),
                    "sharpe":   metrics.get("sharpe", 0),
                    "max_dd":   metrics.get("max_drawdown", 0),
                    "win_rate": metrics.get("win_rate", 0),
                    "trades":   metrics.get("total_trades", 0),
                })
            except Exception as e:
                log.debug(f"{name} failed on {yf_sym}: {e}")

        if not strategy_results:
            return None

        best = max(strategy_results, key=lambda r: r["cagr"])
        alpha = round(best["cagr"] - bh["cagr"], 2)

        # The display winner is never automatically actionable. The strict
        # research service independently validates it and derives its live state.
        from .research import STRATEGIES, build_recommendation
        key_by_label = {value[0]: key for key, value in STRATEGIES.items()}
        strategy_key = key_by_label.get(best["strategy"], "mean_reversion")
        strict = build_recommendation(yf_sym, strategy_key)

        return {
            "symbol":        sym_row.get("symbol", yf_sym.replace(".NS", "")),
            "yf_symbol":     yf_sym,
            "company":       sym_row.get("company_name", "")[:30],
            "sector":        sym_row.get("sector", "Unknown"),
            "best_strategy": best["strategy"],
            "best_cagr":     best["cagr"],
            "best_sharpe":   best["sharpe"],
            "best_max_dd":   best["max_dd"],
            "win_rate":      best["win_rate"],
            "trades":        best["trades"],
            "bh_cagr":       bh["cagr"],
            "alpha":         alpha,
            "all_strategies": strategy_results,
            "strategy_key": strategy_key,
            "setup_state": strict.setup_state,
            "actionable": strict.actionable,
            "eligible": strict.validation.eligible,
            "rejection_reasons": strict.validation.rejection_reasons,
            "next_action": strict.trade_plan.next_action,
        }
    except Exception as e:
        log.debug(f"Failed {yf_sym}: {e}")
        return None


def compute_recommendations(
    universe: str = "nifty50",
    strategies: list[str] | None = None,
    start_date: str = "2021-01-01",
    top_n: int = 10,
    signal_filter: str = "ALL",
    rank_by: str = "composite",
) -> tuple[list[dict], dict]:
    """
    Scan universe with all selected strategies and return top N recommendations.

    Returns:
        (results_list, meta_dict)
        meta: strategy_wins, sector_counts, total_scanned, elapsed_secs
    """
    from src.data.universe import fetch_universe
    from .market import get_signals

    selected = [s for s in (strategies or list(ALL_STRATEGIES)) if s in ALL_STRATEGIES]
    if not selected:
        selected = list(ALL_STRATEGIES)

    cache_key = f"{universe}|{'|'.join(sorted(selected))}|{start_date}"
    now = time.time()
    if cache_key in _CACHE and now - _CACHE[cache_key]["ts"] < _TTL:
        rows = _CACHE[cache_key]["data"]
    else:
        t0 = time.time()
        uni = fetch_universe(universe)  # auto-downloads if CSV not yet cached
        rows = []
        for _, sym_row in uni.iterrows():
            result = _run_stock(sym_row, selected, start_date)
            if result:
                rows.append(result)
        elapsed = round(time.time() - t0, 1)
        for r in rows:
            r["_elapsed"] = elapsed
        _CACHE[cache_key] = {"ts": now, "data": rows}

    # Enrich with live signal data
    sig_df = get_signals()
    sig_map = {}
    if not sig_df.empty:
        sig_map = sig_df.set_index("symbol")[["signal", "score", "confidence"]].to_dict("index")

    enriched = []
    for r in rows:
        r = dict(r)
        info = sig_map.get(r["symbol"], {})
        r["signal"]     = info.get("signal", "HOLD")
        r["score"]      = info.get("score", 0)
        r["confidence"] = info.get("confidence", 0)
        r["composite"]  = _composite_score(r)
        enriched.append(r)

    # Filter by signal
    if signal_filter == "BUY":
        enriched = [r for r in enriched if r["signal"] == "BUY"]
    elif signal_filter == "SELL":
        enriched = [r for r in enriched if r["signal"] == "SELL"]

    # Sort
    sort_map = {
        "composite": "composite",
        "cagr":      "best_cagr",
        "sharpe":    "best_sharpe",
        "alpha":     "alpha",
    }
    sort_col = sort_map.get(rank_by, "composite")
    enriched.sort(key=lambda r: r.get(sort_col, 0), reverse=True)

    top = enriched[:top_n]

    # Meta stats
    strategy_wins: dict[str, int] = {}
    sector_counts: dict[str, int] = {}
    for r in top:
        s = r["best_strategy"]
        strategy_wins[s] = strategy_wins.get(s, 0) + 1
        sec = r["sector"]
        sector_counts[sec] = sector_counts.get(sec, 0) + 1

    elapsed = rows[0].get("_elapsed", 0) if rows else 0
    meta = {
        "strategy_wins":  strategy_wins,
        "sector_counts":  sector_counts,
        "total_scanned":  len(enriched),
        "total_universe": len(rows),
        "elapsed_secs":   elapsed,
        "strategies":     selected,
        "universe":       universe,
        "start_date":     start_date,
        "funnel": {
            "data_valid": len(rows),
            "strategy_eligible": sum(bool(r.get("eligible")) for r in enriched),
            "current_setup": sum(r.get("setup_state") in {"READY", "ACTIVE"} for r in enriched),
            "actionable": sum(bool(r.get("actionable")) for r in enriched),
        },
    }

    return top, meta


def clear_cache() -> None:
    _CACHE.clear()
