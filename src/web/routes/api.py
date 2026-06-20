"""JSON API endpoints — called by client-side JS."""

from flask import Blueprint, jsonify, request
from ..services import market

bp = Blueprint("api", __name__, url_prefix="/api")


@bp.route("/signals")
def signals():
    sig  = market.get_signals()
    sig_filter = request.args.get("signal", "")
    if sig_filter and not sig.empty:
        sig = sig[sig["signal"] == sig_filter.upper()]
    return jsonify(sig.head(200).to_dict(orient="records") if not sig.empty else [])


@bp.route("/universe")
def universe():
    index = request.args.get("index", "nifty500")
    u = market.get_universe(index)
    return jsonify(u[["symbol","yf_symbol","company_name","sector"]].to_dict(orient="records"))


@bp.route("/watchlist", methods=["GET","POST","DELETE"])
def watchlist():
    from ..db import get_db
    conn = get_db()
    if request.method == "GET":
        rows = conn.execute("SELECT * FROM watchlist").fetchall()
        conn.close()
        return jsonify([dict(r) for r in rows])
    elif request.method == "POST":
        body = request.get_json()
        conn.execute("INSERT OR IGNORE INTO watchlist(symbol,company) VALUES(?,?)",
                     (body.get("symbol",""), body.get("company","")))
        conn.commit()
        conn.close()
        return jsonify({"ok": True})
    elif request.method == "DELETE":
        body = request.get_json()
        conn.execute("DELETE FROM watchlist WHERE symbol=?", (body.get("symbol",""),))
        conn.commit()
        conn.close()
        return jsonify({"ok": True})
