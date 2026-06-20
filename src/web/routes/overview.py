from flask import Blueprint, render_template
from ..services import market, charts

bp = Blueprint("overview", __name__)


@bp.route("/")
def index():
    data = market.get_overview_data()
    nifty = market.get_nifty(years=1)
    data["nifty_chart_json"]  = charts.build_nifty_chart(nifty)
    data["donut_json"]        = charts.build_signal_donut(
        data["n_buy"], data["n_sell"], data["n_hold"], data["total_stocks"])
    data["treemap_json"]      = charts.build_sector_treemap(data["sector_data"])
    return render_template("overview.html", **data)
