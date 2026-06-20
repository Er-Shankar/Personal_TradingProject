from flask import Blueprint, render_template
from ..services import market

bp = Blueprint("strategy_lab", __name__)

STRATEGIES = [
    {"key": "ema_cross",       "label": "EMA Cross",
     "desc": "EMA20 crosses above/below EMA50",
     "params": [{"name": "fast_ema", "default": 20}, {"name": "slow_ema", "default": 50}]},
    {"key": "mean_reversion",  "label": "Mean Reversion",
     "desc": "RSI oversold/overbought reversal",
     "params": [{"name": "oversold", "default": 35}, {"name": "overbought", "default": 65}]},
    {"key": "breakout",        "label": "52-Week Breakout",
     "desc": "Price breaks 52-week high with volume",
     "params": [{"name": "vol_multiplier", "default": 1.5}]},
]


@bp.route("/strategy-lab")
def index():
    universe  = market.get_universe("nifty500")
    stock_list = universe[["symbol", "company_name"]].to_dict(orient="records")
    return render_template("strategy_lab.html",
                           stock_list=stock_list, strategies=STRATEGIES)
