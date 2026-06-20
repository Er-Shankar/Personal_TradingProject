from flask import Blueprint, render_template, request
from ..services import market

bp = Blueprint("strategy_lab", __name__)

STRATEGIES = [
    {"key": "supertrend",      "label": "SuperTrend (7,3)",
     "desc": "ATR-based trend flip — most popular NSE swing strategy"},
    {"key": "ema_cross",       "label": "EMA Cross (20/50)",
     "desc": "Golden/death cross on EMA20 vs EMA50"},
    {"key": "adx_ema_cross",   "label": "ADX EMA Cross",
     "desc": "EMA cross filtered by ADX > 25 (trending markets only)"},
    {"key": "breakout",        "label": "52-Week Breakout",
     "desc": "Price breaks 52-week high with volume confirmation"},
    {"key": "donchian",        "label": "Donchian Breakout",
     "desc": "20-day channel breakout — Turtle Trading adaptation"},
    {"key": "momentum_52w",    "label": "52W High Momentum",
     "desc": "Hold stocks in top 10% of 52-week range"},
    {"key": "mean_reversion",  "label": "Mean Reversion (RSI)",
     "desc": "RSI oversold/overbought reversal"},
    {"key": "zscore_reversion","label": "Z-Score Reversion",
     "desc": "Buy when price is 2+ std devs below 20-day mean"},
]


@bp.route("/strategy-lab")
def index():
    universe  = market.get_universe("nifty500")
    stock_list = universe[["symbol", "company_name"]].to_dict(orient="records")
    selected_sym = request.args.get("sym", "RELIANCE.NS")
    selected_strategy = request.args.get("strategy", "supertrend")
    return render_template("strategy_lab.html", stock_list=stock_list, strategies=STRATEGIES,
                           selected_sym=selected_sym, selected_strategy=selected_strategy)
