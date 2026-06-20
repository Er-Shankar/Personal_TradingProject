from flask import Blueprint, render_template
from ..services import market

bp = Blueprint("misc", __name__)


@bp.route("/portfolio")
def portfolio():
    return render_template("portfolio.html")


@bp.route("/journal")
def journal():
    from ..db import get_db
    conn    = get_db()
    entries = conn.execute("SELECT * FROM journal ORDER BY created DESC").fetchall()
    conn.close()
    return render_template("journal.html", entries=entries)


@bp.route("/data-health")
def data_health():
    data = market.get_data_health()
    return render_template("data_health.html", **data)
