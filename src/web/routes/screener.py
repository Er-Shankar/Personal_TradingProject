from flask import Blueprint, render_template
from src.analysis.screener import PRESETS

bp = Blueprint("screener", __name__)


@bp.route("/screener")
def index():
    presets = [
        {"key": k, "desc": v["desc"]} for k, v in PRESETS.items()
    ]
    return render_template("screener.html", presets=presets)
