from flask import Blueprint, render_template, request, jsonify
from ..services import market, charts

bp = Blueprint("stocks", __name__)


@bp.route("/stocks")
def explorer():
    universe = market.get_universe("nifty500")
    stock_list = universe[["symbol", "company_name", "sector"]].to_dict(orient="records")
    return render_template("stocks.html", stock_list=stock_list)


@bp.route("/api/chart/stock")
def stock_chart():
    """JSON endpoint: return Plotly chart for a given stock + options."""
    sym        = request.args.get("sym", "RELIANCE.NS")
    period     = request.args.get("period", "1Y")
    chart_type = request.args.get("chart_type", "candlestick")
    agg        = request.args.get("agg", "D")
    show_ema20  = request.args.get("ema20", "1") == "1"
    show_ema50  = request.args.get("ema50", "1") == "1"
    show_ema200 = request.args.get("ema200", "1") == "1"
    show_bb     = request.args.get("bb", "0") == "1"
    show_volume = request.args.get("vol", "1") == "1"
    show_rsi    = request.args.get("rsi", "1") == "1"
    show_macd   = request.args.get("macd", "0") == "1"
    compare_sym = request.args.get("compare", "")

    import pandas as pd
    df = market.get_stock_df(sym)

    # Period filter
    cutoffs = {
        "1M": pd.DateOffset(months=1), "3M": pd.DateOffset(months=3),
        "6M": pd.DateOffset(months=6), "YTD": None,
        "1Y": pd.DateOffset(years=1),  "3Y": pd.DateOffset(years=3),
        "5Y": pd.DateOffset(years=5),  "Max": None,
    }
    if period == "YTD":
        cutoff = pd.Timestamp(pd.Timestamp.today().year, 1, 1)
        df = df[df["date"] >= cutoff]
    elif period in cutoffs and cutoffs[period] is not None:
        cutoff = pd.Timestamp.today() - cutoffs[period]
        df = df[df["date"] >= cutoff]

    # Custom date range
    start = request.args.get("start")
    end   = request.args.get("end")
    if start:
        df = df[df["date"] >= pd.Timestamp(start)]
    if end:
        df = df[df["date"] <= pd.Timestamp(end)]

    # Compare
    compare_df = None
    if compare_sym:
        cdf = market.get_stock_df(compare_sym)
        if not cdf.empty:
            compare_df = cdf[cdf["date"] >= df["date"].iloc[0]]

    chart_json = charts.build_stock_chart(
        df, chart_type=chart_type, agg=agg,
        show_ema20=show_ema20, show_ema50=show_ema50, show_ema200=show_ema200,
        show_bb=show_bb, show_volume=show_volume, show_rsi=show_rsi, show_macd=show_macd,
        compare_df=compare_df, compare_label=compare_sym,
    )
    return jsonify({"chart": chart_json})


@bp.route("/api/stock/summary")
def stock_summary():
    """Return latest indicator snapshot for the sidebar stats panel."""
    sym = request.args.get("sym", "RELIANCE.NS")
    df  = market.get_stock_df(sym)
    if df.empty:
        return jsonify({})
    lat = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else lat
    chg  = float((lat["close"] - prev["close"]) / prev["close"] * 100)

    signals = market.get_signals()
    sig_row = {}
    if not signals.empty:
        match = signals[signals["yf_symbol"] == sym]
        if not match.empty:
            sig_row = match.iloc[0].to_dict()

    return jsonify({
        "close":     round(float(lat["close"]), 2),
        "chg_pct":   round(chg, 2),
        "rsi":       round(float(lat.get("rsi_14", 0)), 1),
        "ema200_pos": "ABOVE" if float(lat["close"]) > float(lat.get("ema_200", 0)) else "BELOW",
        "vol_ratio": round(float(lat.get("vol_ratio", 1)), 2),
        "w52_pct":   round(float(lat.get("52w_pct", 0)) * 100, 1),
        "atr":       round(float(lat.get("atr_14", 0)), 2),
        "signal":    sig_row.get("signal", "-"),
        "score":     sig_row.get("score", 0),
        "entry":     sig_row.get("entry", "-"),
        "stop_loss": sig_row.get("stop_loss", "-"),
        "target":    sig_row.get("target", "-"),
        "rr_ratio":  sig_row.get("rr_ratio", "-"),
        "reasons":   sig_row.get("reasons", ""),
    })
