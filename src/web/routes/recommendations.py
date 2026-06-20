from flask import Blueprint, render_template
from ..services.market import get_universe
from ..services.recommendations import ALL_STRATEGIES, STRATEGY_COLORS

bp = Blueprint("recommendations", __name__)


@bp.route("/recommendations")
def index():
    strategies = [
        {"key": k, "color": STRATEGY_COLORS.get(k, "#888")}
        for k in ALL_STRATEGIES
    ]
    return render_template(
        "recommendations.html",
        strategies=strategies,
    )
