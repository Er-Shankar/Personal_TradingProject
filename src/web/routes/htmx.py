"""
HTMX partial endpoints — return HTML fragments for in-page swaps.
These are POST handlers that run the heavy computations on demand.
"""

import json
import logging

import pandas as pd
from flask import Blueprint, render_template, request

log = logging.getLogger(__name__)
bp  = Blueprint("htmx", __name__, url_prefix="/htmx")


@bp.route("/screener", methods=["POST"])
def screener_run():
    """Run a screener preset or custom filter, return results table HTML."""
    preset  = request.form.get("preset", "")
    index   = request.form.get("index", "nifty50")
    min_rsi = float(request.form.get("min_rsi", 0))
    max_rsi = float(request.form.get("max_rsi", 100))
    min_price = float(request.form.get("min_price", 0))
    max_price = float(request.form.get("max_price", 999999))
    min_vol   = float(request.form.get("min_vol", 0))
    sort_col  = request.form.get("sort", "rsi_14")

    try:
        from src.analysis.screener import screen
        if preset:
            result = screen(preset=preset, index=index)
        else:
            def custom(r):
                return (min_rsi <= r["rsi_14"] <= max_rsi and
                        min_price <= r["close"] <= max_price and
                        r["vol_ratio"] >= min_vol)
            result = screen(custom_filter=custom, index=index)

        if not result.empty:
            result = result[
                (result["rsi_14"] >= min_rsi) & (result["rsi_14"] <= max_rsi) &
                (result["close"]  >= min_price) & (result["close"] <= max_price) &
                (result["vol_ratio"] >= min_vol)
            ]
            if sort_col in result.columns:
                result = result.sort_values(sort_col)

        rows = result.to_dict(orient="records") if not result.empty else []

        # Add signal column from latest signals if available
        from ..services.market import get_signals
        sig = get_signals()
        if not sig.empty and rows:
            sig_map = sig.set_index("symbol")[["signal","score","confidence"]].to_dict(orient="index")
            for r in rows:
                info = sig_map.get(r["symbol"], {})
                r["signal"]     = info.get("signal", "-")
                r["score"]      = info.get("score", 0)
                r["confidence"] = info.get("confidence", 0)

    except Exception as e:
        log.exception(f"Screener error: {e}")
        rows = []

    return render_template("partials/screener_results.html", rows=rows)


@bp.route("/backtest", methods=["POST"])
def backtest_run():
    """Run a backtest and return the results HTML (metrics + embedded chart JSON)."""
    sym      = request.form.get("sym", "RELIANCE.NS")
    strategy = request.form.get("strategy", "ema_cross")
    capital  = float(request.form.get("capital", 100_000))
    start    = request.form.get("start_date", "2015-01-01")

    try:
        from src.data.downloader import load_symbol
        from src.analysis.indicators import add_all_indicators
        from src.backtest.engine import run_backtest, compare_to_buyhold
        from src.backtest.runner import get_equity_curves
        from ..services.charts import build_equity_curve, build_drawdown_chart, build_monthly_heatmap

        df = load_symbol(sym)
        df = df[df["date"] >= pd.Timestamp(start)].reset_index(drop=True)
        df["date"] = pd.to_datetime(df["date"])
        df = add_all_indicators(df)

        # Load strategy
        strat_map = {
            "ema_cross":      "src.backtest.strategies.ema_cross",
            "mean_reversion": "src.backtest.strategies.mean_reversion",
            "breakout":       "src.backtest.strategies.breakout",
        }
        import importlib
        mod = importlib.import_module(strat_map.get(strategy, "src.backtest.strategies.ema_cross"))
        df_sig = mod.generate_signals(df.copy())

        metrics, trades, equity = run_backtest(df_sig, initial_capital=capital)
        bh      = compare_to_buyhold(df, initial_capital=capital)
        bh_eq   = df.set_index("date")["close"]
        bh_eq   = bh_eq / bh_eq.iloc[0] * capital

        curves = {strategy.replace("_"," ").title(): equity, "Buy & Hold": bh_eq}
        eq_chart  = build_equity_curve(curves)
        dd_chart  = build_drawdown_chart(curves)
        mh_chart  = build_monthly_heatmap(equity) if not equity.empty else "{}"

        trades_list = trades.head(50).to_dict(orient="records") if not trades.empty else []
        bh["strategy"] = "Buy & Hold"
        metrics["strategy"] = strategy.replace("_"," ").title()

    except Exception as e:
        log.exception(f"Backtest error: {e}")
        metrics = {"error": str(e)}
        bh = {}
        trades_list = []
        eq_chart = dd_chart = mh_chart = "{}"

    return render_template("partials/backtest_results.html",
        metrics=metrics, bh=bh, trades=trades_list,
        eq_chart=eq_chart, dd_chart=dd_chart, mh_chart=mh_chart,
        capital=capital)


@bp.route("/signals-table", methods=["GET"])
def signals_table():
    sig_filter = request.args.get("signal", "BUY")
    from ..services.market import get_signals
    sig = get_signals()
    rows = []
    if not sig.empty:
        filtered = sig[sig["signal"] == sig_filter].to_dict(orient="records")
        rows = filtered
    return render_template("partials/signals_table.html", rows=rows, signal_type=sig_filter)
